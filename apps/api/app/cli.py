"""Comandos de linha de comando.

    python -m app.cli create-admin --email voce@integradata.com.br --name "Seu Nome"
    python -m app.cli seed

A senha do create-admin é pedida no terminal (ou lida de ADMIN_PASSWORD, útil em scripts).
"""

import argparse
import asyncio
import getpass
import os
import sys

import app.models  # noqa: F401  (registra todas as tabelas: as FKs entre módulos precisam)
from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.errors import AppError
from app.modules.auth import service
from app.seed_data import seed_crm_data


async def _create_admin(email: str, name: str, password: str) -> None:
    async with get_sessionmaker()() as db:
        user = await service.create_user(
            db, email=email, name=name, password=password, role="admin"
        )
        await db.commit()
        print(f"Admin criado: {user.email} ({user.id})")


async def _seed() -> None:
    settings = get_settings()
    if settings.app_env != "development":
        sys.exit("O seed só roda com APP_ENV=development.")
    email = os.environ.get("SEED_ADMIN_EMAIL", "admin@integradata.local")
    password = os.environ.get("SEED_ADMIN_PASSWORD", "admin-dev-12345")
    async with get_sessionmaker()() as db:
        admin = await service.get_user_by_email(db, email)
        if admin:
            print(f"Seed: admin {email} já existe.")
        else:
            admin = await service.create_user(
                db, email=email, name="Admin Integradata", password=password, role="admin"
            )
            await db.commit()
            print(f"Seed: admin criado -> {email} / {password}")
        await seed_crm_data(db, admin)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p_admin = sub.add_parser("create-admin", help="Cria um usuário administrador")
    p_admin.add_argument("--email", required=True)
    p_admin.add_argument("--name", required=True)

    sub.add_parser("seed", help="Popula o banco com dados de desenvolvimento")

    args = parser.parse_args()

    try:
        if args.command == "create-admin":
            password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Senha: ")
            if not os.environ.get("ADMIN_PASSWORD") and password != getpass.getpass(
                "Repita a senha: "
            ):
                sys.exit("As senhas não conferem.")
            asyncio.run(_create_admin(args.email, args.name, password))
        elif args.command == "seed":
            asyncio.run(_seed())
    except AppError as exc:
        sys.exit(f"Erro: {exc.message}")


if __name__ == "__main__":
    main()
