"""Base pública de CNPJ (Receita Federal) em cópia local enxuta (ADR-063).

Por que uma cópia local: os Parquet do espelho no Hugging Face não vêm ordenados por cidade, então
qualquer busca remota acaba lendo os ~4,5 GB inteiros (uns 10 minutos por busca). O worker baixa
tudo uma vez por mês, guarda só as empresas ATIVAS com as colunas usadas, já com razão social,
porte e MEI, ordenadas por UF/município. Assim cada busca é uma consulta local de segundos.

Pastas em CNPJ_DATA_DIR (volume "cnpj" no Docker, compartilhado entre API e worker):
  current.json       qual competência está em uso + resumo (linhas, data da montagem)
  state.json         andamento da sincronização (o worker escreve, a API lê)
  2026-11/           estabelecimentos.parquet, cnaes.parquet, municipios.parquet
  build-2026-11/     temporária, enquanto monta (os brutos são apagados arquivo a arquivo)

Nenhuma consulta vai para a internet na hora da busca. O download usa o httpx (respeita proxy).
"""

import asyncio
import json
import logging
import os
import re
import shutil
import time
import unicodedata
from collections.abc import Callable
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import duckdb
import httpx

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger("app.leads.cnpj")

# Pastas do espelho (uma por tabela da Receita) e o arquivo final.
FINAL_GLOB = "estab_*.parquet"  # um arquivo por lote de UFs
# Linhas por lote na montagem: ~3,5 milhões cabem em 1 GB de memória sem disco temporário.
BATCH_ROWS = 3_500_000
# Sincronização "rodando" há mais que isso é tratada como interrompida.
STALE_AFTER_S = 5 * 3600
# Folga de disco além dos maiores arquivos que ficam no disco ao mesmo tempo.
DISK_MARGIN = 3 * 1024**3

# Colunas usadas de cada tabela: apelido -> nomes possíveis no Parquet (o espelho já mudou
# nomes entre versões; ex.: ddd1/ddd_1). A primeira que existir é usada.
ESTAB_COLUMNS: dict[str, tuple[str, ...]] = {
    "cnpj_basico": ("cnpj_basico",),
    "cnpj_ordem": ("cnpj_ordem",),
    "cnpj_dv": ("cnpj_dv",),
    "matriz_filial": ("identificador_matriz_filial", "matriz_filial"),
    "nome_fantasia": ("nome_fantasia",),
    "situacao": ("situacao_cadastral",),
    "inicio": ("data_inicio_atividade", "data_inicio"),
    "cnae": ("cnae_fiscal_principal", "cnae_principal"),
    "cnae_sec": ("cnae_fiscal_secundaria", "cnae_secundaria"),
    "tipo_logradouro": ("tipo_logradouro",),
    "logradouro": ("logradouro",),
    "numero": ("numero",),
    "complemento": ("complemento",),
    "bairro": ("bairro",),
    "cep": ("cep",),
    "uf": ("uf",),
    "municipio": ("municipio",),
    "ddd1": ("ddd1", "ddd_1"),
    "tel1": ("telefone1", "telefone_1"),
    "ddd2": ("ddd2", "ddd_2"),
    "tel2": ("telefone2", "telefone_2"),
    "email": ("correio_eletronico", "email"),
}
EMPRESA_COLUMNS: dict[str, tuple[str, ...]] = {
    "cnpj_basico": ("cnpj_basico",),
    "razao_social": ("razao_social",),
    "natureza": ("natureza_juridica",),
    "porte": ("porte_empresa", "porte"),
}
SIMPLES_COLUMNS: dict[str, tuple[str, ...]] = {
    "cnpj_basico": ("cnpj_basico",),
    "opcao_mei": ("opcao_mei",),
}
CODE_COLUMNS: dict[str, tuple[str, ...]] = {
    "codigo": ("codigo", "cod"),
    "descricao": ("descricao", "nome"),
}


# --- Caminhos e estado -----------------------------------------------------------------------


def data_dir() -> Path:
    path = Path(get_settings().cnpj_data_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _write_json(path: Path, data: dict[str, Any]) -> None:
    """Escrita atômica (a API pode estar lendo o arquivo nesse instante)."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, default=str))
    os.replace(tmp, path)


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def read_state() -> dict[str, Any]:
    state = _read_json(data_dir() / "state.json") or {"status": "idle"}
    if state.get("status") == "running" and time.time() - float(state.get("heartbeat", 0)) > (
        STALE_AFTER_S
    ):
        state.update(status="error", error="A atualização anterior parou no meio. Tente de novo.")
    return state


def write_state(**values: Any) -> None:
    state = _read_json(data_dir() / "state.json") or {}
    state.update(values, heartbeat=time.time())
    _write_json(data_dir() / "state.json", state)


def mark_interrupted() -> None:
    """Na partida do worker: uma sincronização "rodando" morreu junto com o worker anterior."""
    if (_read_json(data_dir() / "state.json") or {}).get("status") == "running":
        write_state(status="error", error="A atualização foi interrompida (o worker reiniciou).")


def current() -> dict[str, Any] | None:
    """Base em uso, ou None se ainda não foi baixada."""
    info = _read_json(data_dir() / "current.json")
    if not info or not info.get("dir"):
        return None
    folder = data_dir() / str(info["dir"])
    if not any(folder.glob(FINAL_GLOB)):
        return None
    return {**info, "path": str(folder)}


def require_current() -> dict[str, Any]:
    info = current()
    if info is None:
        state = read_state()
        if state.get("status") == "running":
            raise AppError(
                409,
                "cnpj_base_syncing",
                "A base de CNPJ ainda está sendo baixada. Acompanhe o andamento nesta tela.",
            )
        raise AppError(
            409,
            "cnpj_base_missing",
            'A base de CNPJ ainda não foi baixada. Clique em "Baixar base de CNPJ".',
        )
    return info


# --- Texto ---------------------------------------------------------------------------------


def norm(value: Any) -> str:
    """Sem acentos, maiúsculas, hífen/apóstrofo viram espaço: "São João del-Rei" = "SAO JOAO DEL
    REI" (é assim que a Receita escreve)."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(c for c in text if not unicodedata.combining(c)).upper()
    text = re.sub(r"[-'`\u00b4.]", " ", text)  # hífen, apóstrofos e acento agudo solto
    return re.sub(r"\s+", " ", text).strip()


# --- DuckDB --------------------------------------------------------------------------------


def _connect(temp_dir: Path | None = None) -> duckdb.DuckDBPyConnection:
    settings = get_settings()
    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{_safe_size(settings.cnpj_memory_limit)}'")
    con.execute(f"SET threads = {max(1, int(settings.cnpj_threads))}")
    con.execute("SET preserve_insertion_order = false")
    if temp_dir is not None:
        temp_dir.mkdir(parents=True, exist_ok=True)
        con.execute(f"SET temp_directory = '{_sql_path(temp_dir)}'")
    return con


def _safe_size(value: str) -> str:
    if not re.fullmatch(r"\d+(\.\d+)?\s?(KB|MB|GB|KiB|MiB|GiB)", value.strip(), re.IGNORECASE):
        return "1GB"
    return value.strip()


def _sql_path(path: Path | str) -> str:
    """Caminho dentro de um literal SQL (só usamos caminhos montados por nós)."""
    return str(path).replace("'", "''")


def _columns(con: duckdb.DuckDBPyConnection, source: str) -> list[str]:
    return [row[0] for row in con.execute(f"DESCRIBE SELECT * FROM {source}").fetchall()]


def _select(
    available: list[str], wanted: dict[str, tuple[str, ...]], required: tuple[str, ...]
) -> str:
    """Monta `CAST("coluna_real" AS VARCHAR) AS apelido` para cada apelido."""
    lower = {c.lower(): c for c in available}
    parts = []
    for alias, candidates in wanted.items():
        real = next((lower[c] for c in candidates if c in lower), None)
        if real is None:
            if alias in required:
                raise RuntimeError(
                    f"A base de CNPJ mudou: não achei a coluna {candidates[0]} "
                    f"(colunas: {', '.join(available)})."
                )
            parts.append(f"CAST(NULL AS VARCHAR) AS {alias}")
        else:
            parts.append(f'CAST("{real}" AS VARCHAR) AS {alias}')
    return ", ".join(parts)


# --- Download ------------------------------------------------------------------------------


def _repo(competencia: str) -> str:
    return get_settings().cnpj_dataset.format(competencia=competencia)


def _months_back(n: int) -> list[str]:
    now = datetime.now(UTC)
    year, month = now.year, now.month
    out = []
    for _ in range(n):
        out.append(f"{year}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return out


async def list_folder(client: httpx.AsyncClient, competencia: str, folder: str) -> list[dict]:
    """Arquivos .parquet de uma pasta do espelho: [{"path": ..., "size": ...}]."""
    url = f"{get_settings().cnpj_hub_url}/api/datasets/{_repo(competencia)}/tree/main/{folder}"
    res = await client.get(url)
    if res.status_code != 200:
        return []
    items = res.json()
    return [
        {"path": i["path"], "size": int(i.get("size") or 0)}
        for i in items
        if isinstance(i, dict) and i.get("type") == "file" and i["path"].endswith(".parquet")
    ]


async def latest_competencia(client: httpx.AsyncClient) -> str:
    """Competência mais recente publicada (o espelho sai alguns dias depois da Receita)."""
    for comp in _months_back(8):
        if await list_folder(client, comp, "estabelecimentos"):
            return comp
    raise RuntimeError("Não encontrei a base de CNPJ no Hugging Face (últimos 8 meses).")


async def _download(
    client: httpx.AsyncClient,
    competencia: str,
    path: str,
    dest: Path,
    on_bytes: Callable[[int], None],
) -> None:
    url = f"{get_settings().cnpj_hub_url}/datasets/{_repo(competencia)}/resolve/main/{path}"
    for attempt in range(1, 4):
        try:
            async with client.stream("GET", url) as res:
                res.raise_for_status()
                with dest.open("wb") as fh:
                    async for chunk in res.aiter_bytes(1024 * 1024):
                        fh.write(chunk)
                        on_bytes(len(chunk))
            return
        except (httpx.HTTPError, OSError) as exc:
            await asyncio.to_thread(dest.unlink, missing_ok=True)
            if attempt == 3:
                raise RuntimeError(f"Falha ao baixar {path}: {exc}") from exc
            logger.warning("download falhou, tentando de novo", extra={"path": path})
            await asyncio.sleep(10 * attempt)


# --- Montagem ------------------------------------------------------------------------------


def _slim_estab(raw: Path, out: Path, temp: Path) -> int:
    """Um arquivo bruto de estabelecimentos -> só ativos (situação 02) e as colunas usadas."""
    con = _connect(temp)
    try:
        src = f"read_parquet('{_sql_path(raw)}')"
        cols = _select(
            _columns(con, src), ESTAB_COLUMNS, ("cnpj_basico", "cnae", "uf", "municipio")
        )
        con.execute(
            f"""COPY (
                SELECT * EXCLUDE (situacao) FROM (SELECT {cols} FROM {src})
                WHERE situacao = '02' OR situacao = '2'
            ) TO '{_sql_path(out)}' (FORMAT parquet, COMPRESSION zstd)"""
        )
        row = con.execute(f"SELECT count(*) FROM read_parquet('{_sql_path(out)}')").fetchone()
        return int(row[0]) if row else 0
    finally:
        con.close()


def _batches(counts: list[tuple[str, int]], max_rows: int) -> list[list[str]]:
    """Agrupa UFs em lotes de até `max_rows` linhas (SP sozinho; estados pequenos juntos)."""
    batches: list[list[str]] = []
    size = 0
    for uf, n in sorted(counts, key=lambda c: c[0]):
        if not batches or size + n > max_rows:
            batches.append([])
            size = 0
        batches[-1].append(uf)
        size += n
    return batches


def _final(
    stage: Path,
    empresas: Path,
    simples: Path | None,
    out_dir: Path,
    temp: Path,
    on_batch: Callable[[int, int], None] | None = None,
) -> int:
    """Junta ativos + razão social/porte/natureza + MEI, um lote de UFs por vez.

    Juntar tudo de uma vez e ordenar gastou ~15 GB de disco temporário; por lote de UFs o
    DuckDB monta a tabela de junção só com os estabelecimentos do lote (cabe na memória) e não
    usa disco extra. Cada arquivo sai ordenado por UF/município/CNAE: a consulta de uma cidade
    pula os blocos das outras (estatísticas min/max do Parquet).
    """
    con = _connect(temp)
    try:
        stage_src = f"read_parquet('{_sql_path(stage)}/*.parquet')"
        counts = [
            (str(uf), int(n))
            for uf, n in con.execute(f"SELECT uf, count(*) FROM {stage_src} GROUP BY 1").fetchall()
            if uf and re.fullmatch(r"[A-Z]{2}", str(uf))
        ]
        emp_src = f"read_parquet('{_sql_path(empresas)}/*.parquet')"
        emp_cols = _select(_columns(con, emp_src), EMPRESA_COLUMNS, ("cnpj_basico", "razao_social"))
        mei_join = ""
        mei_col = "false AS mei"
        if simples is not None:
            sim_src = f"read_parquet('{_sql_path(simples)}')"
            sim_cols = _select(_columns(con, sim_src), SIMPLES_COLUMNS, ("cnpj_basico",))
            mei_join = (
                f"LEFT JOIN (SELECT DISTINCT cnpj_basico FROM (SELECT {sim_cols} FROM {sim_src}) "
                "WHERE opcao_mei = 'S' AND cnpj_basico IN (SELECT cnpj_basico FROM e)) s "
                "ON s.cnpj_basico = e.cnpj_basico"
            )
            mei_col = "s.cnpj_basico IS NOT NULL AS mei"
        batches = _batches(counts, BATCH_ROWS)
        total = 0
        for i, ufs in enumerate(batches, start=1):
            if on_batch:
                on_batch(i, len(batches))
            out = out_dir / f"estab_{i:02d}.parquet"
            in_ufs = ", ".join(f"'{uf}'" for uf in ufs)  # validadas acima: 2 letras
            con.execute(
                f"""COPY (
                    WITH e AS (SELECT * FROM {stage_src} WHERE uf IN ({in_ufs})),
                    -- A Receita tem CNPJ básico repetido em "empresas" (raro): um por básico,
                    -- senão a junção duplica as filiais.
                    emp AS (
                        SELECT cnpj_basico, any_value(razao_social) AS razao_social,
                            any_value(natureza) AS natureza, any_value(porte) AS porte
                        FROM (SELECT {emp_cols} FROM {emp_src})
                        WHERE cnpj_basico IN (SELECT cnpj_basico FROM e)
                        GROUP BY cnpj_basico
                    )
                    SELECT
                        e.cnpj_basico || e.cnpj_ordem || e.cnpj_dv AS cnpj,
                        e.cnpj_basico,
                        e.matriz_filial = '1' AS matriz,
                        e.nome_fantasia, emp.razao_social, emp.natureza, emp.porte,
                        {mei_col},
                        e.inicio, e.cnae, e.cnae_sec,
                        e.tipo_logradouro, e.logradouro, e.numero, e.complemento, e.bairro,
                        e.cep, e.uf, ltrim(e.municipio, '0') AS municipio,
                        e.ddd1, e.tel1, e.ddd2, e.tel2, lower(e.email) AS email
                    FROM e
                    LEFT JOIN emp ON emp.cnpj_basico = e.cnpj_basico
                    {mei_join}
                    ORDER BY e.uf, ltrim(e.municipio, '0'), e.cnae
                ) TO '{_sql_path(out)}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 100000)"""
            )
            row = con.execute(f"SELECT count(*) FROM read_parquet('{_sql_path(out)}')").fetchone()
            total += int(row[0]) if row else 0
        return total
    finally:
        con.close()


def _codes(raw: Path, out: Path) -> int:
    """Tabelas pequenas (CNAEs, municípios) -> (codigo, descricao)."""
    con = _connect()
    try:
        src = f"read_parquet('{_sql_path(raw)}')"
        cols = _select(_columns(con, src), CODE_COLUMNS, ("codigo", "descricao"))
        con.execute(f"COPY (SELECT {cols} FROM {src}) TO '{_sql_path(out)}' (FORMAT parquet)")
        row = con.execute(f"SELECT count(*) FROM read_parquet('{_sql_path(out)}')").fetchone()
        return int(row[0]) if row else 0
    finally:
        con.close()


async def sync(
    *, force: bool = False, transport: httpx.AsyncBaseTransport | None = None
) -> dict[str, Any]:
    """Baixa a competência mais recente e monta a base local (job do worker).

    Sem `force`, não faz nada se a base em uso já é a mais recente.
    """
    started = datetime.now(UTC).isoformat()
    write_state(
        status="running",
        step="Procurando a base mais recente",
        progress=0,
        started_at=started,
        error=None,
    )
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(60, read=300), follow_redirects=True, transport=transport
        ) as client:
            comp = await latest_competencia(client)
            using = current()
            if using and using.get("competencia") == comp and not force:
                write_state(
                    status="ready",
                    step="A base já está atualizada",
                    progress=100,
                    competencia=comp,
                    finished_at=datetime.now(UTC).isoformat(),
                )
                return {"competencia": comp, "updated": False}
            result = await _build(client, comp)
    except Exception as exc:
        logger.exception("sincronização da base de CNPJ falhou")
        # Não deixa GBs de arquivos pela metade no disco.
        for leftover in data_dir().glob("build-*"):
            await asyncio.to_thread(shutil.rmtree, leftover, True)
        write_state(status="error", error=str(exc)[:500], step="Falhou")
        raise
    write_state(
        status="ready",
        step="Base pronta",
        progress=100,
        competencia=comp,
        finished_at=datetime.now(UTC).isoformat(),
        error=None,
    )
    return {**result, "updated": True}


async def _build(client: httpx.AsyncClient, comp: str) -> dict[str, Any]:
    root = data_dir()
    build = root / f"build-{comp}"
    shutil.rmtree(build, ignore_errors=True)
    raw, stage, temp = build / "raw", build / "stage", build / "tmp"
    for p in (raw, stage, temp, raw / "empresas"):
        p.mkdir(parents=True, exist_ok=True)

    estab = await list_folder(client, comp, "estabelecimentos")
    empresas = await list_folder(client, comp, "empresas")
    simples = await list_folder(client, comp, "simples")
    cnaes = await list_folder(client, comp, "cnaes")
    municipios = await list_folder(client, comp, "municipios")
    if not estab or not empresas or not cnaes or not municipios:
        raise RuntimeError(f"A base {comp} está incompleta no Hugging Face.")

    total = sum(f["size"] for f in estab + empresas + simples + cnaes + municipios) or 1
    # No pior momento ficam no disco: o maior bruto + todas as empresas + simples + o que já foi
    # montado (bem menor que os brutos).
    need = max(f["size"] for f in estab) + sum(f["size"] for f in empresas + simples)
    free = shutil.disk_usage(root).free
    if free < need + DISK_MARGIN:
        raise RuntimeError(
            f"Espaço em disco insuficiente: preciso de {(need + DISK_MARGIN) / 1024**3:.1f} GB "
            f"livres e há {free / 1024**3:.1f} GB."
        )

    done = 0
    last_report = 0.0

    def on_bytes(n: int) -> None:
        nonlocal done, last_report
        done += n
        if time.monotonic() - last_report > 5:  # não reescreve o estado a cada MB
            last_report = time.monotonic()
            write_state(progress=min(90, int(done * 90 / total)))

    # 1) Estabelecimentos: baixa um, reduz aos ativos, apaga o bruto (economiza disco).
    for i, f in enumerate(estab, start=1):
        write_state(step=f"Baixando estabelecimentos ({i} de {len(estab)})")
        dest = raw / f"estab{i}.parquet"
        await _download(client, comp, f["path"], dest, on_bytes)
        write_state(step=f"Filtrando empresas ativas ({i} de {len(estab)})")
        await asyncio.to_thread(_slim_estab, dest, stage / f"estab{i}.parquet", temp)
        await asyncio.to_thread(dest.unlink, missing_ok=True)

    # 2) Empresas (razão social, porte), Simples (MEI) e as tabelas de códigos.
    for i, f in enumerate(empresas, start=1):
        write_state(step=f"Baixando razão social e porte ({i} de {len(empresas)})")
        await _download(client, comp, f["path"], raw / "empresas" / f"emp{i}.parquet", on_bytes)
    simples_file: Path | None = None
    if simples:
        write_state(step="Baixando o Simples Nacional (MEI)")
        simples_file = raw / "simples.parquet"
        await _download(client, comp, simples[0]["path"], simples_file, on_bytes)
    for name, files in (("cnaes", cnaes), ("municipios", municipios)):
        await _download(client, comp, files[0]["path"], raw / f"{name}.parquet", on_bytes)

    # 3) Arquivo final, já ordenado, numa pasta nova; só depois troca o "current".
    write_state(step="Montando a base", progress=91)
    final = build / "final"
    final.mkdir(exist_ok=True)

    def on_batch(i: int, n: int) -> None:
        write_state(step=f"Montando a base ({i} de {n})", progress=91 + int(8 * i / n))

    rows = await asyncio.to_thread(
        _final, stage, raw / "empresas", simples_file, final, temp, on_batch
    )
    n_cnaes = await asyncio.to_thread(_codes, raw / "cnaes.parquet", final / "cnaes.parquet")
    await asyncio.to_thread(_codes, raw / "municipios.parquet", final / "municipios.parquet")
    if rows == 0 or n_cnaes == 0:
        raise RuntimeError("A base montada ficou vazia; nada foi trocado.")

    target = root / comp
    shutil.rmtree(target, ignore_errors=True)
    os.replace(final, target)
    _write_json(
        root / "current.json",
        {"dir": comp, "competencia": comp, "rows": rows, "built_at": datetime.now(UTC).isoformat()},
    )
    shutil.rmtree(build, ignore_errors=True)
    # Competências antigas: quem estiver lendo um arquivo aberto continua lendo (Linux).
    for old in root.iterdir():
        if old.is_dir() and old.name != comp and re.fullmatch(r"(build-)?\d{4}-\d{2}", old.name):
            shutil.rmtree(old, ignore_errors=True)
    lookup_tables.cache_clear()
    return {"competencia": comp, "rows": rows}


# --- Consulta ------------------------------------------------------------------------------


@lru_cache(maxsize=2)
def lookup_tables(folder: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(CNAEs, municípios) da base em uso; em cache por pasta (muda a cada competência)."""
    con = _connect()
    try:
        cnaes_file = _sql_path(Path(folder) / "cnaes.parquet")
        cnaes = con.execute(
            f"SELECT codigo, descricao FROM read_parquet('{cnaes_file}')"
            " WHERE codigo IS NOT NULL ORDER BY codigo"
        ).fetchall()
        municipios = con.execute(
            "SELECT ltrim(codigo, '0'), descricao FROM "
            f"read_parquet('{_sql_path(Path(folder) / 'municipios.parquet')}')"
        ).fetchall()
    finally:
        con.close()
    return [(str(c), str(d or "")) for c, d in cnaes], [
        (str(c), str(d or "")) for c, d in municipios
    ]


def municipality_codes(folder: str, city: str) -> tuple[list[str], list[str]]:
    """Códigos da Receita para o nome da cidade (+ sugestões quando não acha)."""
    _, municipios = lookup_tables(folder)
    target = norm(city)
    codes = [c for c, name in municipios if norm(name) == target]
    if codes:
        return codes, []
    similar = sorted({name.title() for _, name in municipios if target and target in norm(name)})
    return [], similar[:8]


def query_city(
    folder: str,
    *,
    uf: str,
    municipios: list[str],
    cnae_prefixes: list[str],
    secondary: bool = False,
    opened_from: str | None = None,
    opened_to: str | None = None,
    bairro: str | None = None,
    name_contains: str | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Empresas ativas da cidade com as atividades pedidas.

    Também devolve, por linha, em quantas empresas da CIDADE o mesmo e-mail/telefone aparece
    (contato repetido em várias empresas = quase sempre o escritório de contabilidade), e o DDD
    mais comum da cidade.
    """
    path = _sql_path(Path(folder) / FINAL_GLOB)
    params: list[Any] = [uf, *municipios]
    in_list = ", ".join("?" for _ in municipios)
    cnae_conds = []
    for prefix in cnae_prefixes:
        cnae_conds.append("starts_with(c.cnae, ?)")
        params.append(prefix)
        if secondary:
            cnae_conds.append("regexp_matches(coalesce(c.cnae_sec, ''), ?)")
            params.append(f"(^|,){prefix}")
    where = [f"({' OR '.join(cnae_conds)})"]
    if opened_from:
        where.append("c.inicio >= ?")
        params.append(opened_from)
    if opened_to:
        where.append("c.inicio <= ?")
        params.append(opened_to)
    if bairro:
        where.append("strip_accents(upper(coalesce(c.bairro, ''))) LIKE ?")
        params.append(f"%{norm(bairro)}%")
    if name_contains:
        where.append(
            "strip_accents(upper(coalesce(c.nome_fantasia, '') || ' ' || "
            "coalesce(c.razao_social, ''))) LIKE ?"
        )
        params.append(f"%{norm(name_contains)}%")
    sql = f"""
        WITH city AS (
            SELECT * FROM read_parquet('{path}')
            WHERE uf = ? AND municipio IN ({in_list})
        ),
        emails AS (
            SELECT email AS k, count(DISTINCT cnpj_basico) AS n FROM city
            WHERE coalesce(email, '') <> '' GROUP BY 1
        ),
        phones AS (
            SELECT k, count(DISTINCT cnpj_basico) AS n FROM (
                SELECT cnpj_basico, ddd1 || tel1 AS k FROM city WHERE coalesce(tel1, '') <> ''
                UNION ALL
                SELECT cnpj_basico, ddd2 || tel2 FROM city WHERE coalesce(tel2, '') <> ''
            ) GROUP BY 1
        )
        SELECT c.*,
            coalesce(e.n, 0) AS email_shared,
            coalesce(p1.n, 0) AS tel1_shared,
            coalesce(p2.n, 0) AS tel2_shared
        FROM city c
        LEFT JOIN emails e ON e.k = c.email
        LEFT JOIN phones p1 ON p1.k = c.ddd1 || c.tel1
        LEFT JOIN phones p2 ON p2.k = c.ddd2 || c.tel2
        WHERE {" AND ".join(where)}
    """
    mode_sql = f"""SELECT mode(ltrim(ddd1, '0')) FROM read_parquet('{path}')
                   WHERE uf = ? AND municipio IN ({in_list}) AND coalesce(ddd1, '') <> ''"""
    con = _connect()
    try:
        cur = con.execute(sql, params)
        names = [d[0] for d in cur.description or []]
        rows = []
        seen: set[str] = set()
        for r in cur.fetchall():
            row = dict(zip(names, r, strict=True))
            if row["cnpj"] not in seen:  # garantia: um resultado por CNPJ
                seen.add(row["cnpj"])
                rows.append(row)
        mode = con.execute(mode_sql, [uf, *municipios]).fetchone()
    finally:
        con.close()
    return rows, (str(mode[0]) if mode and mode[0] else None)
