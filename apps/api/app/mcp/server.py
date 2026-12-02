"""Monta o servidor MCP e a aplicação ASGI que o FastAPI pendura em /mcp."""

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette

from app.mcp import tools
from app.mcp.asgi import MCPAuthApp

INSTRUCTIONS = (
    "CRM da Integradata (empresa de software, automação, dados e growth em Patos de Minas - MG). "
    "Responda em português. Antes de criar um contato, procure com search_contacts para não "
    "duplicar. Valores em reais como texto decimal (ex.: '1500.00'). Não existe tool de excluir; "
    "para pausar campanha confirme com a pessoa antes."
)


def build() -> tuple[MCPServer, Starlette, MCPAuthApp]:
    """Cria um servidor novo (um por app: os testes criam vários apps)."""
    server = MCPServer(name="CRM Integradata", instructions=INSTRUCTIONS, version="1.0")
    tools.register(server)
    inner = server.streamable_http_app(
        streamable_http_path="/",
        # Sem estado: cada requisição é independente (cabe atrás do Caddy e de vários workers).
        stateless_http=True,
        json_response=True,
        # Proteção de DNS rebinding é para servidores locais; aqui o acesso exige API Key.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    return server, inner, MCPAuthApp(inner)
