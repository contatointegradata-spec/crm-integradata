"""Situação de pagamento da conta de anúncios.

A Meta só aceita criar campanha se a conta de anúncios estiver ativa e tiver forma de pagamento.
Sem isso o erro só aparece no meio da criação ("Atualize a forma de pagamento..."). Aqui o CRM
consulta antes e mostra o link direto para a Central de Cobranças.
"""

from typing import Any

from app.core.errors import AppError
from app.modules.marketing.meta.client import MetaClient, MetaError

_PENDING = "A conta de anúncios tem pagamento pendente. Quite o saldo na Central de Cobranças."

# account_status da Meta → (pode anunciar?, mensagem)
STATUS: dict[int, tuple[bool, str]] = {
    1: (True, ""),
    2: (False, "A conta de anúncios está desativada pela Meta."),
    3: (
        False,
        "A conta de anúncios tem pagamento pendente. Quite o saldo na Central de Cobranças.",
    ),
    7: (False, "A conta de anúncios está em análise de risco pela Meta."),
    8: (
        False,
        "A conta de anúncios tem pagamento pendente. Quite o saldo na Central de Cobranças.",
    ),
    9: (True, "A conta de anúncios está em período de carência: confira o pagamento."),
    100: (False, "A conta de anúncios está sendo encerrada."),
    101: (False, "A conta de anúncios foi encerrada."),
}
NO_PAYMENT = (
    "A conta de anúncios ainda não tem forma de pagamento. Cadastre um cartão, Pix ou boleto na "
    "Central de Cobranças da Meta e tente de novo."
)


def billing_url(ad_account_id: str) -> str:
    return (
        "https://business.facebook.com/billing_hub/payment_settings/"
        f"?asset_id={ad_account_id.removeprefix('act_')}"
    )


async def check(client: MetaClient, ad_account_id: str) -> dict[str, Any]:
    """{ok, message, billing_url}. Se a Meta não responder os campos, não bloqueia (ok=True)."""
    url = billing_url(ad_account_id)
    try:
        info = await client.get(
            ad_account_id, {"fields": "account_status,disable_reason,funding_source_details"}
        )
    except MetaError:
        return {"ok": True, "message": "", "billing_url": url}
    if "account_status" not in info:
        return {"ok": True, "message": "", "billing_url": url}
    ok, message = STATUS.get(int(info["account_status"]), (True, ""))
    if ok and not info.get("funding_source_details"):
        ok, message = False, NO_PAYMENT
    return {"ok": ok, "message": message, "billing_url": url}


async def require_ready(client: MetaClient, ad_account_id: str) -> None:
    state = await check(client, ad_account_id)
    if not state["ok"]:
        raise AppError(
            402, "billing_required", state["message"], details={"billing_url": state["billing_url"]}
        )
