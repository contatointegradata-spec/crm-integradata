"""Catálogo de objetivos de campanha (o mesmo do Gerenciador de Anúncios da Meta, v27.0).

A Meta organiza a criação em três escolhas, e o assistente do CRM segue a mesma ordem:

1. **Objetivo** da campanha (`objective`): Reconhecimento, Tráfego, Engajamento, Leads,
   Promoção do app e Vendas (os "ODAX", `OUTCOME_*`).
2. **Local da conversão** (`destination_type` do conjunto): site, WhatsApp, Messenger,
   Direct do Instagram, ligações, formulário instantâneo, a própria publicação...
3. **Meta de desempenho** (`optimization_goal` do conjunto): o que a Meta tenta maximizar
   (cliques, visualizações da página de destino, conversas, conversões do pixel...).

Cada chave de `GOALS` é um par objetivo + local. As metas de desempenho permitidas ficam em
`optimizations` (a primeira é a padrão). `needs` diz o que o anúncio exige:

- `page`: Página do Facebook escolhida em Integrações (promoted_object.page_id).
- `ig`: Instagram ligado à Página.
- `link`: link de destino (site).
- `form`: formulário instantâneo (Lead Ads) da Página.
- `pixel`: pixel da Meta + evento de conversão (promoted_object.pixel_id/custom_event_type).
- `phone`: telefone para o botão "Ligar agora".
- `app`: app cadastrado na Meta + link da loja (promoted_object.application_id/object_store_url).
- `video`: o criativo precisa ser um vídeo.
- `post`: o criativo é uma publicação já feita (turbinar).

Este arquivo não fala com a Meta: é só a tabela. A tela pede o catálogo em
`GET /marketing/goals`, então front e back nunca ficam desencontrados.

Fora do assistente (use o Gerenciador): catálogo de produtos (Advantage+ catálogo), lojas,
eventos do Facebook, check-in e anúncios de categoria especial (crédito, emprego, moradia,
política), que exigem verificações extras da Meta.
"""

from typing import Any

OBJECTIVES: list[dict[str, str]] = [
    {
        "key": "awareness",
        "objective": "OUTCOME_AWARENESS",
        "label": "Reconhecimento",
        "hint": "Mostrar a marca para o maior número de pessoas da região.",
    },
    {
        "key": "traffic",
        "objective": "OUTCOME_TRAFFIC",
        "label": "Tráfego",
        "hint": "Levar pessoas para o site, WhatsApp, Messenger, perfil ou ligação.",
    },
    {
        "key": "engagement",
        "objective": "OUTCOME_ENGAGEMENT",
        "label": "Engajamento",
        "hint": "Conversas, curtidas, seguidores, visualizações de vídeo e interações.",
    },
    {
        "key": "leads",
        "objective": "OUTCOME_LEADS",
        "label": "Leads",
        "hint": "Cadastros de interessados: formulário, site, mensagens ou ligações.",
    },
    {
        "key": "app",
        "objective": "OUTCOME_APP_PROMOTION",
        "label": "Promoção do app",
        "hint": "Instalações do seu aplicativo (precisa do app cadastrado na Meta).",
    },
    {
        "key": "sales",
        "objective": "OUTCOME_SALES",
        "label": "Vendas",
        "hint": "Compras no site (pixel) ou vendas por conversa e ligação.",
    },
]
OBJECTIVE_BY_KEY = {o["key"]: o for o in OBJECTIVES}

# Metas de desempenho: rótulo em pt-BR para a tela.
OPTIMIZATION_LABELS: dict[str, str] = {
    "REACH": "Alcance (mais pessoas diferentes)",
    "IMPRESSIONS": "Impressões (mais vezes)",
    "AD_RECALL_LIFT": "Lembrança do anúncio",
    "THRUPLAY": "ThruPlay (vídeo assistido 15 s ou até o fim)",
    "TWO_SECOND_CONTINUOUS_VIDEO_VIEWS": "Visualizações de 2 segundos",
    "LINK_CLICKS": "Cliques no link",
    "LANDING_PAGE_VIEWS": "Visualizações da página de destino",
    "VISIT_INSTAGRAM_PROFILE": "Visitas ao perfil do Instagram",
    "CONVERSATIONS": "Conversas iniciadas",
    "QUALITY_CALL": "Ligações",
    "POST_ENGAGEMENT": "Engajamento com a publicação",
    "PAGE_LIKES": "Curtidas na Página",
    "OFFSITE_CONVERSIONS": "Conversões no site (pixel)",
    "LEAD_GENERATION": "Leads (cadastros)",
    "QUALITY_LEAD": "Leads de qualidade (mais propensos a virar cliente)",
    "APP_INSTALLS": "Instalações do app",
}
VIDEO_OPTIMIZATIONS = ("THRUPLAY", "TWO_SECOND_CONTINUOUS_VIDEO_VIEWS")

# Eventos padrão do pixel (custom_event_type) oferecidos nas metas de conversão.
PIXEL_EVENTS: dict[str, str] = {
    "PURCHASE": "Compra",
    "LEAD": "Lead",
    "COMPLETE_REGISTRATION": "Cadastro concluído",
    "CONTACT": "Contato",
    "SCHEDULE": "Agendamento",
    "SUBMIT_APPLICATION": "Envio de inscrição",
    "INITIATED_CHECKOUT": "Início da finalização da compra",
    "ADD_TO_CART": "Adicionar ao carrinho",
    "ADD_PAYMENT_INFO": "Informações de pagamento",
    "CONTENT_VIEW": "Visualização de conteúdo",
    "SEARCH": "Pesquisa",
    "SUBSCRIBE": "Assinatura",
    "START_TRIAL": "Início de teste grátis",
    "FIND_LOCATION": "Encontrar localização",
}

# Botões (call_to_action) que a pessoa pode escolher nos objetivos com link.
LINK_CTAS: dict[str, str] = {
    "LEARN_MORE": "Saiba mais",
    "CONTACT_US": "Fale conosco",
    "SIGN_UP": "Cadastre-se",
    "GET_QUOTE": "Solicitar orçamento",
    "SHOP_NOW": "Comprar agora",
    "BOOK_NOW": "Reservar",
    "APPLY_NOW": "Inscreva-se",
    "SUBSCRIBE": "Assinar",
    "GET_OFFER": "Obter oferta",
    "ORDER_NOW": "Pedir agora",
    "DOWNLOAD": "Baixar",
    "WATCH_MORE": "Assistir mais",
}

# Botões fixos (definidos pelo objetivo) + os de link: rótulos como aparecem no anúncio.
CTA_LABELS: dict[str, str] = {
    **LINK_CTAS,
    "WHATSAPP_MESSAGE": "Enviar mensagem",
    "MESSAGE_PAGE": "Enviar mensagem",
    "INSTAGRAM_MESSAGE": "Enviar mensagem",
    "VIEW_INSTAGRAM_PROFILE": "Ver perfil do Instagram",
    "CALL_NOW": "Ligar agora",
    "LIKE_PAGE": "Seguir",  # a Meta trocou "Curtir Página" por "Seguir"
    "INSTALL_MOBILE_APP": "Instalar agora",
}

# Botão que o objetivo impõe (a pessoa não escolhe). Espelha campaigns.call_to_action.
_FIXED_CTA_BY_DESTINATION = {
    "WHATSAPP": "WHATSAPP_MESSAGE",
    "MESSENGER": "MESSAGE_PAGE",
    "INSTAGRAM_DIRECT": "INSTAGRAM_MESSAGE",
    "INSTAGRAM_PROFILE": "VIEW_INSTAGRAM_PROFILE",
    "PHONE_CALL": "CALL_NOW",
    "ON_PAGE": "LIKE_PAGE",
}


# Anúncios de conversa (WhatsApp, Messenger, Direct): o botão padrão é "Enviar mensagem", mas dá
# para trocar o texto do botão (ex.: "Saiba mais"). O clique continua abrindo a conversa.
# A Meta não publica a lista oficial para esses anúncios: se recusar, o CRM volta para o padrão.
MESSAGE_CTA_CHOICES = ("LEARN_MORE", "SHOP_NOW", "BOOK_NOW", "GET_QUOTE", "CONTACT_US")
_MESSAGE_DESTINATIONS = ("WHATSAPP", "MESSENGER", "INSTAGRAM_DIRECT")


def cta_choices(goal_key: str) -> list[str]:
    """Botões que a pessoa pode escolher neste objetivo (vazio = não escolhe)."""
    goal = GOALS[goal_key]
    if goal["destination_type"] in _MESSAGE_DESTINATIONS:
        default = _FIXED_CTA_BY_DESTINATION[goal["destination_type"]]
        return [default, *MESSAGE_CTA_CHOICES]
    return []


def fixed_cta(goal_key: str) -> str | None:
    if goal_key == "leads":
        return "SIGN_UP"
    if goal_key == "app_installs":
        return "INSTALL_MOBILE_APP"
    return _FIXED_CTA_BY_DESTINATION.get(GOALS[goal_key]["destination_type"] or "")


PLACEMENTS: dict[str, str] = {
    "facebook": "Facebook",
    "instagram": "Instagram",
    "messenger": "Messenger",
    "audience_network": "Audience Network",
    "threads": "Threads",
}

# Tipos de local que usam o mesmo formato de criativo (ver campaigns.creative_spec).
_MSG = {"WHATSAPP": "whatsapp", "MESSENGER": "messenger", "INSTAGRAM_DIRECT": "instagram"}


def _g(
    group: str,
    label: str,
    destination: str | None,
    optimizations: list[str],
    *,
    needs: tuple[str, ...] = (),
    cta: str | None = "LEARN_MORE",
    platforms: list[str] | None = None,
    pixel_event: str | None = None,
    hint: str = "",
) -> dict[str, Any]:
    return {
        "group": group,
        "objective": OBJECTIVE_BY_KEY[group]["objective"],
        "label": label,
        "destination_type": destination,
        "optimizations": optimizations,
        "optimization_goal": optimizations[0],  # padrão (compatível com o código antigo)
        "needs": needs,
        "cta": cta,
        "platforms": platforms,
        "pixel_event": pixel_event,
        "hint": hint,
    }


_PAGE_MSG = ("page",)
_WEB_CONV = ["OFFSITE_CONVERSIONS", "LANDING_PAGE_VIEWS", "LINK_CLICKS"]

GOALS: dict[str, dict[str, Any]] = {
    # --- Reconhecimento ---------------------------------------------------------------------
    "awareness": _g(
        "awareness",
        "Alcance na região",
        None,
        ["REACH", "IMPRESSIONS", "AD_RECALL_LIFT", "THRUPLAY"],
        needs=("link",),
        hint="Bom para Página nova: muita gente vê a marca por pouco dinheiro.",
    ),
    # --- Tráfego ----------------------------------------------------------------------------
    "traffic": _g(
        "traffic",
        "Site",
        "WEBSITE",
        ["LINK_CLICKS", "LANDING_PAGE_VIEWS", "REACH", "IMPRESSIONS"],
        needs=("link",),
        hint="Use 'Visualizações da página de destino' se o site tiver o pixel.",
    ),
    "traffic_whatsapp": _g(
        "traffic",
        "WhatsApp",
        "WHATSAPP",
        ["LINK_CLICKS"],
        needs=_PAGE_MSG,
        cta="WHATSAPP_MESSAGE",
        hint="Cliques que abrem o WhatsApp (para conversas, prefira Engajamento).",
    ),
    "traffic_messenger": _g(
        "traffic",
        "Messenger",
        "MESSENGER",
        ["LINK_CLICKS"],
        needs=_PAGE_MSG,
        cta="MESSAGE_PAGE",
        platforms=["facebook"],
    ),
    "instagram_profile": _g(
        "traffic",
        "Perfil do Instagram",
        "INSTAGRAM_PROFILE",
        ["VISIT_INSTAGRAM_PROFILE"],
        needs=("ig",),
        cta="VIEW_INSTAGRAM_PROFILE",
        platforms=["instagram"],
        hint="Leva pessoas ao perfil: ótimo para ganhar seguidores no Instagram.",
    ),
    "traffic_calls": _g(
        "traffic",
        "Ligações",
        "PHONE_CALL",
        ["QUALITY_CALL"],
        needs=("page", "phone"),
        cta="CALL_NOW",
        platforms=["facebook", "instagram"],
    ),
    # --- Engajamento ------------------------------------------------------------------------
    "whatsapp": _g(
        "engagement",
        "Mensagens no WhatsApp",
        "WHATSAPP",
        ["CONVERSATIONS"],
        needs=_PAGE_MSG,
        cta="WHATSAPP_MESSAGE",
        hint="A Página precisa ter o WhatsApp Business ligado.",
    ),
    "messenger": _g(
        "engagement",
        "Mensagens no Messenger",
        "MESSENGER",
        ["CONVERSATIONS"],
        needs=_PAGE_MSG,
        cta="MESSAGE_PAGE",
        platforms=["facebook"],
    ),
    "instagram_direct": _g(
        "engagement",
        "Mensagens no Direct do Instagram",
        "INSTAGRAM_DIRECT",
        ["CONVERSATIONS"],
        needs=("page", "ig"),
        cta="INSTAGRAM_MESSAGE",
        platforms=["instagram"],
    ),
    "video_views": _g(
        "engagement",
        "Visualizações do vídeo",
        "ON_VIDEO",
        ["THRUPLAY", "TWO_SECOND_CONTINUOUS_VIDEO_VIEWS"],
        needs=("video",),
        hint="Quem assistir pode virar público de remarketing depois.",
    ),
    "post_engagement": _g(
        "engagement",
        "Turbinar uma publicação",
        "ON_POST",
        ["POST_ENGAGEMENT"],
        needs=("post",),
        cta=None,
        hint="Curtidas, comentários e compartilhamentos numa publicação já feita.",
    ),
    "page_likes": _g(
        "engagement",
        "Seguidores da Página",
        "ON_PAGE",
        ["PAGE_LIKES"],
        needs=("page",),
        cta="LIKE_PAGE",
        platforms=["facebook"],
        hint="Ideal para Página nova: ganha seguidores no Facebook.",
    ),
    "engagement_website": _g(
        "engagement",
        "Interações no site",
        "WEBSITE",
        ["OFFSITE_CONVERSIONS", "LANDING_PAGE_VIEWS", "LINK_CLICKS"],
        needs=("link", "pixel"),
        pixel_event="CONTENT_VIEW",
    ),
    "engagement_calls": _g(
        "engagement",
        "Ligações",
        "PHONE_CALL",
        ["QUALITY_CALL"],
        needs=("page", "phone"),
        cta="CALL_NOW",
        platforms=["facebook", "instagram"],
    ),
    # --- Leads ------------------------------------------------------------------------------
    "leads": _g(
        "leads",
        "Formulário instantâneo",
        "ON_AD",
        ["LEAD_GENERATION", "QUALITY_LEAD"],
        needs=("page", "form"),
        cta="SIGN_UP",
        hint="O cadastro cai direto no CRM (Lead Ads), com a tag Meta Ads.",
    ),
    "leads_website": _g(
        "leads",
        "Site (pixel)",
        "WEBSITE",
        _WEB_CONV,
        needs=("link", "pixel"),
        pixel_event="LEAD",
        cta="SIGN_UP",
    ),
    "leads_whatsapp": _g(
        "leads",
        "WhatsApp",
        "WHATSAPP",
        ["CONVERSATIONS"],
        needs=_PAGE_MSG,
        cta="WHATSAPP_MESSAGE",
    ),
    "leads_messenger": _g(
        "leads",
        "Messenger",
        "MESSENGER",
        ["CONVERSATIONS"],
        needs=_PAGE_MSG,
        cta="MESSAGE_PAGE",
        platforms=["facebook"],
    ),
    "leads_instagram": _g(
        "leads",
        "Direct do Instagram",
        "INSTAGRAM_DIRECT",
        ["CONVERSATIONS"],
        needs=("page", "ig"),
        cta="INSTAGRAM_MESSAGE",
        platforms=["instagram"],
    ),
    "leads_calls": _g(
        "leads",
        "Ligações",
        "PHONE_CALL",
        ["QUALITY_CALL"],
        needs=("page", "phone"),
        cta="CALL_NOW",
        platforms=["facebook", "instagram"],
    ),
    # --- Promoção do app --------------------------------------------------------------------
    "app_installs": _g(
        "app",
        "Instalações do app",
        None,
        ["APP_INSTALLS", "LINK_CLICKS"],
        needs=("app",),
        cta="INSTALL_MOBILE_APP",
        platforms=["facebook", "instagram", "audience_network"],
    ),
    # --- Vendas -----------------------------------------------------------------------------
    "sales_website": _g(
        "sales",
        "Site (pixel)",
        "WEBSITE",
        _WEB_CONV,
        needs=("link", "pixel"),
        pixel_event="PURCHASE",
        cta="SHOP_NOW",
        hint="Com a Conversions API ligada, as vendas fechadas no CRM também contam.",
    ),
    "sales_whatsapp": _g(
        "sales",
        "WhatsApp",
        "WHATSAPP",
        ["CONVERSATIONS"],
        needs=_PAGE_MSG,
        cta="WHATSAPP_MESSAGE",
    ),
    "sales_messenger": _g(
        "sales",
        "Messenger",
        "MESSENGER",
        ["CONVERSATIONS"],
        needs=_PAGE_MSG,
        cta="MESSAGE_PAGE",
        platforms=["facebook"],
    ),
    "sales_instagram": _g(
        "sales",
        "Direct do Instagram",
        "INSTAGRAM_DIRECT",
        ["CONVERSATIONS"],
        needs=("page", "ig"),
        cta="INSTAGRAM_MESSAGE",
        platforms=["instagram"],
    ),
    "sales_calls": _g(
        "sales",
        "Ligações",
        "PHONE_CALL",
        ["QUALITY_CALL"],
        needs=("page", "phone"),
        cta="CALL_NOW",
        platforms=["facebook", "instagram"],
    ),
}

# Objetivos que dizem à Meta qual Página promover (promoted_object.page_id).
PAGE_GOALS = tuple(k for k, g in GOALS.items() if "page" in g["needs"])
# Objetivos que só funcionam com o Instagram ligado à Página.
IG_GOALS = tuple(k for k, g in GOALS.items() if "ig" in g["needs"])


def messaging_app(goal_key: str) -> str | None:
    """'whatsapp' | 'messenger' | 'instagram' para objetivos de conversa; senão None."""
    return _MSG.get(GOALS[goal_key]["destination_type"] or "")


def catalog() -> dict[str, Any]:
    """O catálogo para a tela (`GET /marketing/goals`)."""
    return {
        "objectives": OBJECTIVES,
        "goals": [
            {
                "key": key,
                "group": g["group"],
                "label": g["label"],
                "hint": g["hint"],
                "destination_type": g["destination_type"],
                "optimizations": [
                    {"key": o, "label": OPTIMIZATION_LABELS[o]} for o in g["optimizations"]
                ],
                "needs": list(g["needs"]),
                "platforms": g["platforms"],
                "pixel_event": g["pixel_event"],
                "cta": g["cta"],
                "fixed_cta": fixed_cta(key),
                "cta_choices": cta_choices(key),
            }
            for key, g in GOALS.items()
        ],
        "pixel_events": [{"key": k, "label": v} for k, v in PIXEL_EVENTS.items()],
        "ctas": [{"key": k, "label": v} for k, v in LINK_CTAS.items()],
        "cta_labels": CTA_LABELS,
        "placements": [{"key": k, "label": v} for k, v in PLACEMENTS.items()],
    }
