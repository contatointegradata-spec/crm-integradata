"""Busca de leads pela base de CNPJ (ADR-063).

O "Hugging Face" é simulado (httpx.MockTransport servindo Parquet gerado aqui), mas o download,
a montagem (DuckDB) e a consulta são os de verdade. O Claude também é simulado.
"""

import json
import os
from datetime import timedelta
from pathlib import Path
from typing import Any

import anthropic
import duckdb
import httpx
import httpx2
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import text
from app.core.clock import today_local
from app.core.config import get_settings
from app.modules.automations.models import AutomationRun
from app.modules.contacts.models import Contact
from app.modules.leads import ai, cnpj, cnpj_base
from app.modules.webhooks.models import WebhookDelivery

COMP = "2026-11"
REPO = f"cnpjaberto/cnpj-dados-receita-brasil-{COMP}"


def make_cnpj(basico: str, ordem: str = "0001") -> str:
    """CNPJ válido (com dígitos verificadores) a partir do básico de 8 dígitos."""
    base = basico + ordem
    dv1 = text._cnpj_dv(base, text._CNPJ_W1)
    dv2 = text._cnpj_dv(base + dv1, text._CNPJ_W2)
    return base + dv1 + dv2


RECENT = (today_local() - timedelta(days=100)).strftime("%Y%m%d")
# basico, situação, cnae, uf, município, ddd1, tel1, e-mail, início, fantasia
ESTAB = [
    ("11111111", "02", "8630503", "MG", "4959", "34", "998765432", "clinica.a@gmail.com", RECENT,
     "Clínica A"),
    ("22222222", "02", "8630503", "MG", "4959", "34", "88887777",
     "contato@contabilidadex.com.br", "20150101", "Clínica B"),
    ("33333333", "02", "8630503", "MG", "4959", "34", "38221234", "atendimento@abc.com.br",
     "20100101", None),
    ("44444444", "02", "9313100", "MG", "4959", "34", "38220000", "atendimento@abc.com.br",
     "20100101", "Academia D"),
    ("55555555", "02", "8630504", "MG", "4959", "34", "38221111", "atendimento@abc.com.br",
     "20100101", "Dentista E"),
    ("66666666", "08", "8630503", "MG", "4959", "34", "38222222", None, "20100101", "Fechada F"),
    ("77777777", "02", "8630503", "PB", "2117", "83", "999990000", None, "20100101", "Patos PB"),
    ("88888888", "02", "8630503", "MG", "4959", "31", "991234567", None, "20200101", "Clínica H"),
]  # fmt: skip
CNPJS = {b: make_cnpj(b) for b, *_ in ESTAB}


def _write(con: duckdb.DuckDBPyConnection, sql: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    con.execute(f"COPY ({sql}) TO '{path}' (FORMAT parquet)")


def build_fake_dataset(root: Path) -> dict[str, Path]:
    con = duckdb.connect()

    def lit(v: Any) -> str:
        return "NULL" if v is None else "'" + str(v).replace("'", "''") + "'"

    rows = []
    for b, sit, cnae_, uf, mun, ddd, tel, email, ini, fant in ESTAB:
        c = CNPJS[b]
        rows.append(
            f"SELECT {lit(b)} cnpj_basico, {lit(c[8:12])} cnpj_ordem, {lit(c[12:])} cnpj_dv, "
            f"'1' identificador_matriz_filial, {lit(fant)} nome_fantasia, {lit(sit)} "
            f"situacao_cadastral, {lit(ini)} data_inicio_atividade, {lit(cnae_)} "
            f"cnae_fiscal_principal, NULL::VARCHAR cnae_fiscal_secundaria, 'RUA' tipo_logradouro, "
            f"'DONA LUIZA' logradouro, '10' numero, NULL::VARCHAR complemento, 'CENTRO' bairro, "
            f"'38700164' cep, {lit(uf)} uf, {lit(mun)} municipio, {lit(ddd)} ddd1, {lit(tel)} "
            f"telefone1, NULL::VARCHAR ddd2, NULL::VARCHAR telefone2, {lit(email)} "
            "correio_eletronico"
        )
    files: dict[str, Path] = {}
    half = len(rows) // 2
    for i, chunk in enumerate((rows[:half], rows[half:])):
        files[f"estabelecimentos/estabelecimentos{i}.parquet"] = root / f"estab{i}.parquet"
        _write(con, " UNION ALL ".join(chunk), root / f"estab{i}.parquet")
    emp = [
        f"SELECT {lit(b)} cnpj_basico, {lit('RAZAO ' + b)} razao_social, '2062' natureza_juridica, "
        f"'50' qualificacao_responsavel, '0,00' capital_social, "
        f"{lit('01' if b != '22222222' else '03')} porte_empresa, NULL::VARCHAR ente_federativo"
        for b, *_ in ESTAB
    ]
    # CNPJ básico repetido (acontece na base real): não pode duplicar a empresa.
    emp.append(emp[0])
    files["empresas/empresas0.parquet"] = root / "emp0.parquet"
    _write(con, " UNION ALL ".join(emp), root / "emp0.parquet")
    files["simples/simples.parquet"] = root / "simples.parquet"
    _write(
        con,
        "SELECT '88888888' cnpj_basico, 'S' opcao_simples, '20200101' data_opcao_simples, "
        "'00000000' data_exclusao_simples, 'S' opcao_mei, '20200101' data_opcao_mei, "
        "'00000000' data_exclusao_mei",
        root / "simples.parquet",
    )
    files["cnaes/cnaes.parquet"] = root / "cnaes.parquet"
    _write(
        con,
        "SELECT * FROM (VALUES ('8630503', 'Atividade médica ambulatorial restrita a consultas'),"
        " ('8630504', 'Atividade odontológica'),"
        " ('9313100', 'Atividades de condicionamento físico'),"
        " ('6920601', 'Atividades de contabilidade')) t(codigo, descricao)",
        root / "cnaes.parquet",
    )
    files["municipios/municipios.parquet"] = root / "municipios.parquet"
    _write(
        con,
        "SELECT * FROM (VALUES ('4959', 'PATOS DE MINAS'), ('2117', 'PATOS'), "
        "('0001', 'GUAJARA-MIRIM')) t(codigo, descricao)",
        root / "municipios.parquet",
    )
    con.close()
    return files


def hub_transport(files: dict[str, Path]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        tree = f"/api/datasets/{REPO}/tree/main/"
        if path.startswith(tree):
            folder = path[len(tree) :]
            items = [
                {"type": "file", "path": p, "size": f.stat().st_size}
                for p, f in files.items()
                if p.startswith(folder + "/")
            ]
            return httpx.Response(200, json=items)
        if path.startswith("/api/datasets/"):
            return httpx.Response(404, json={"error": "not found"})
        resolve = f"/datasets/{REPO}/resolve/main/"
        if path.startswith(resolve) and path[len(resolve) :] in files:
            return httpx.Response(200, content=files[path[len(resolve) :]].read_bytes())
        return httpx.Response(404)

    return httpx.MockTransport(handler)


CRITERIA = {
    "nicho": "clínica médica",
    "cidade": "Patos de Minas",
    "uf": "MG",
    "cnaes": ["8630503", "9999999"],  # o segundo não existe: tem de ser descartado
    "filtros": {
        "com_telefone": False,
        "com_celular": False,
        "com_email": False,
        "sem_contador": False,
        "portes": [],
        "aberta_desde": None,
        "aberta_ate": None,
        "bairro": None,
        "nome_contem": None,
        "incluir_cnae_secundario": False,
    },
    "limite": 300,
    "pergunta": None,
}


def _claude_message(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {
            "input_tokens": 100,
            "output_tokens": 200,
            "cache_read_input_tokens": 20000,
            "cache_creation_input_tokens": 0,
        },
    }


class FakeClaude:
    def __init__(self) -> None:
        self.bodies: list[dict[str, Any]] = []
        self.criteria: dict[str, Any] = json.loads(json.dumps(CRITERIA))

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.bodies.append(body)
        if "qualifica" in str(body.get("system")):
            empresas = json.loads(body["messages"][0]["content"])["empresas"]
            leads = [
                {
                    "place_id": e["place_id"],
                    "score": 80 if e["celular"] else 40,
                    "motivo": f"{e['nome']}: {e['atividade']}",
                    "primeira_mensagem": f"Olá, {e['nome']}!",
                }
                for e in empresas
            ]
            return httpx2.Response(200, json=_claude_message({"leads": leads}))
        return httpx2.Response(200, json=_claude_message(self.criteria))


@pytest.fixture
async def base(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Base montada de verdade (download simulado) numa pasta temporária."""
    monkeypatch.setattr(get_settings(), "cnpj_data_dir", str(tmp_path / "cnpj"))
    cnpj_base.lookup_tables.cache_clear()
    files = build_fake_dataset(tmp_path / "hub")
    result = await cnpj_base.sync(transport=hub_transport(files))
    assert result["updated"] and result["competencia"] == COMP
    return tmp_path / "cnpj"


@pytest.fixture
def claude(monkeypatch: pytest.MonkeyPatch) -> FakeClaude:
    fake = FakeClaude()
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "sk-test")
    monkeypatch.setattr(get_settings(), "google_places_api_key", "")
    monkeypatch.setattr(
        ai,
        "_client",
        lambda _http: anthropic.AsyncAnthropic(
            api_key="sk-test",
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(fake)),
            max_retries=0,
        ),
    )
    return fake


# --- Unidades ------------------------------------------------------------------------------


def test_phone_rules() -> None:
    assert cnpj.parse_phone("34", "998765432") == ("+5534998765432", True, False)
    # Celular antigo de 8 dígitos: ganha o 9.
    assert cnpj.parse_phone("034", "88887777") == ("+5534988887777", True, True)
    assert cnpj.parse_phone("34", "38221234") == ("+553438221234", False, False)
    assert cnpj.parse_phone("34", "12345678") == (None, False, False)  # não é fixo nem celular
    assert cnpj.parse_phone("34", "812345678") == (None, False, False)  # 9 dígitos sem o 9
    assert cnpj.parse_phone(None, "998765432") == (None, False, False)  # sem DDD


def test_cnae_resolution_and_batches() -> None:
    catalog = [("8630501", "a"), ("8630503", "b"), ("9313100", "c")]
    prefixes, covered = cnpj.resolve_cnaes(["8630", "8630503", "0000", "x"], catalog)
    assert prefixes == ["8630"] and [c["codigo"] for c in covered] == ["8630501", "8630503"]
    assert cnpj_base._batches([("SP", 9), ("AC", 1), ("MG", 3), ("AL", 1)], 4) == [
        ["AC", "AL"],
        ["MG"],
        ["SP"],
    ]
    assert cnpj_base.norm("São João del-Rei") == "SAO JOAO DEL REI"
    assert cnpj.email_kind("fiscal@escritorio.com", "8630503") == "provavel_contador"
    assert cnpj.email_kind("fiscal@escritorio.com", "6920601") == "dominio_proprio"
    assert cnpj.email_kind("ana@gmail.com", "8630503") == "gratuito"


# --- Base local ----------------------------------------------------------------------------


async def test_sync_builds_local_base(base: Path) -> None:
    info = cnpj_base.current()
    assert info and info["competencia"] == COMP
    assert info["rows"] == 7  # só ativas (F está baixada); o básico repetido não duplica
    assert cnpj_base.read_state()["status"] == "ready"
    assert not [p for p in os.listdir(base) if p.startswith("build-")]  # nada pela metade
    codes, _ = cnpj_base.municipality_codes(info["path"], "patos de minas")
    assert codes == ["4959"]
    none, similar = cnpj_base.municipality_codes(info["path"], "Patos")
    assert none == ["2117"] and similar == []


async def test_status_and_missing_base(
    logged_client: AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, claude: Any
) -> None:
    monkeypatch.setattr(get_settings(), "cnpj_data_dir", str(tmp_path / "vazia"))
    data = (await logged_client.get("/api/v1/leads/status")).json()
    assert data["cnpj"]["ready"] is False and data["cnpj"]["sync_status"] == "idle"
    res = await logged_client.post(
        "/api/v1/leads/search", json={"prompt": "clínicas em Patos de Minas", "source": "cnpj"}
    )
    assert res.status_code == 409 and res.json()["code"] == "cnpj_base_missing"
    # Sem Redis configurado não há worker para baixar.
    monkeypatch.setattr(get_settings(), "redis_url", "")
    res = await logged_client.post("/api/v1/leads/cnpj/sync")
    assert res.status_code == 503 and res.json()["code"] == "worker_unavailable"


# --- Busca e cadastro em Empresas ----------------------------------------------------------


async def test_search_signals_and_import_companies(
    logged_client: AsyncClient, db: AsyncSession, base: Path, claude: FakeClaude
) -> None:
    # B já está em Empresas: aparece marcada e a importação só vincula.
    b = await logged_client.post(
        "/api/v1/companies", json={"name": "Clínica B já cadastrada", "cnpj": CNPJS["22222222"]}
    )
    assert b.status_code == 201, b.text
    status = (await logged_client.get("/api/v1/leads/status")).json()
    assert status["cnpj"]["ready"] and status["cnpj"]["competencia"] == COMP

    # "auto" sem chave do Google = base de CNPJ.
    res = await logged_client.post(
        "/api/v1/leads/search", json={"prompt": "clínicas médicas em Patos de Minas"}
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["source"] == "cnpj" and data["places_calls"] == 0
    assert data["criteria"]["cnaes"] == ["8630503"]  # o código inventado foi descartado
    assert data["criteria"]["competencia"] == COMP
    by_cnpj = {r["cnpj"]: r for r in data["results"]}
    # Só clínicas ATIVAS de Patos de Minas/MG (nem a fechada, nem a de Patos/PB, nem a academia).
    assert set(by_cnpj) == {CNPJS[b] for b in ("11111111", "22222222", "33333333", "88888888")}

    a = by_cnpj[CNPJS["11111111"]]
    assert a["phone"] == "+5534998765432" and a["is_mobile"] and a["size"] == "me"
    assert {"celular", "aberta_recente"} <= set(a["signals"])
    assert a["cnae_label"] == "Atividade médica ambulatorial restrita a consultas"
    assert a["legal_name"] == "RAZAO 11111111" and a["score"] == 80
    b_row = by_cnpj[CNPJS["22222222"]]
    assert b_row["phone"] == "+5534988887777" and "celular_9" in b_row["signals"]
    assert "email_contador" in b_row["signals"] and b_row["existing_company_id"]
    c = by_cnpj[CNPJS["33333333"]]
    assert c["name"] == "RAZAO 33333333"  # sem nome fantasia: usa a razão social
    assert "contato_compartilhado" in c["signals"]  # mesmo e-mail em 3 empresas da cidade
    h = by_cnpj[CNPJS["88888888"]]
    assert {"ddd_de_fora", "mei"} <= set(h["signals"]) and h["size"] == "mei"
    # A melhor (celular direto, aberta há pouco) vem primeiro.
    assert data["results"][0]["cnpj"] == CNPJS["11111111"]

    interpret, qualify = claude.bodies[0], claude.bodies[1]
    assert interpret["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "8630503 Atividade médica" in interpret["system"][0]["text"]
    assert json.loads(qualify["messages"][0]["content"])["fonte"] == "cnpj"

    # "Importar" (contatos) não aceita resultado da base de CNPJ: não pode virar contato/tag.
    ids = [r["id"] for r in data["results"]]
    res = await logged_client.post("/api/v1/leads/import", json={"result_ids": ids})
    assert res.json()["imported"] == 0

    res = await logged_client.post("/api/v1/leads/import-companies", json={"result_ids": ids})
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["imported"] == 3 and out["existing"] == 1 and len(out["company_ids"]) == 4

    listed = (await logged_client.get("/api/v1/companies", params={"q": "Clínica A"})).json()
    a_company = (await logged_client.get(f"/api/v1/companies/{listed['items'][0]['id']}")).json()
    assert a_company["cnpj"] == CNPJS["11111111"] and a_company["tags"] == []
    assert a_company["legal_name"] == "RAZAO 11111111" and a_company["size"] == "me"
    assert a_company["phone"] == "+5534998765432" and a_company["state"] == "MG"
    assert a_company["city"] == "Patos de Minas" and a_company["zip_code"] is None
    assert a_company["source"] == "Busca de leads (CNPJ)" and a_company["segment"] == (
        "Clínica médica"
    )
    assert "Atividade principal: 8630503" in a_company["notes"]
    assert "Sugestão de primeira mensagem" in a_company["notes"]

    # Nada disparou fluxo: nenhum contato, automação ou webhook.
    assert await db.scalar(select(func.count()).select_from(Contact)) == 0
    assert await db.scalar(select(func.count()).select_from(AutomationRun)) == 0
    assert await db.scalar(select(func.count()).select_from(WebhookDelivery)) == 0

    again = await logged_client.post("/api/v1/leads/import-companies", json={"result_ids": ids})
    assert again.json() == {"imported": 0, "existing": 0, "skipped": 4, "company_ids": []}
    after = (await logged_client.get(f"/api/v1/leads/searches/{data['id']}")).json()
    assert {r["status"] for r in after["results"]} == {"imported"}
    assert all(r["company_id"] for r in after["results"])


async def test_filters_city_and_question(
    logged_client: AsyncClient, base: Path, claude: FakeClaude
) -> None:
    claude.criteria["filtros"].update(com_celular=True, sem_contador=True)
    res = await logged_client.post(
        "/api/v1/leads/search",
        json={"prompt": "clínicas com WhatsApp sem contador", "source": "cnpj", "qualify": False},
    )
    assert res.status_code == 201, res.text
    got = {r["cnpj"] for r in res.json()["results"]}
    # B: o e-mail é do contador, mas o celular é dela (passa); C não tem celular.
    assert got == {CNPJS[b] for b in ("11111111", "22222222", "88888888")}
    assert all(r["score"] is None for r in res.json()["results"])

    claude.criteria = {**CRITERIA, "cidade": "Patos de Mina"}
    res = await logged_client.post(
        "/api/v1/leads/search", json={"prompt": "clínicas em Patos de Mina", "source": "cnpj"}
    )
    assert res.status_code == 422 and res.json()["code"] == "city_not_found"

    claude.criteria = {**CRITERIA, "cnaes": ["0000000"]}
    res = await logged_client.post(
        "/api/v1/leads/search", json={"prompt": "coisas em Patos de Minas", "source": "cnpj"}
    )
    assert res.status_code == 422 and res.json()["code"] == "needs_detail"

    claude.criteria = {**CRITERIA, "pergunta": "Que tipo de negócio?"}
    res = await logged_client.post(
        "/api/v1/leads/search", json={"prompt": "me traga empresas", "source": "cnpj"}
    )
    assert res.status_code == 422 and "tipo de negócio" in res.json()["message"]


async def test_sync_skips_when_up_to_date(base: Path, tmp_path: Path) -> None:
    files = build_fake_dataset(tmp_path / "hub2")
    result = await cnpj_base.sync(transport=hub_transport(files))
    assert result == {"competencia": COMP, "updated": False}
