#!/usr/bin/env python3
"""Renova o token de longa duração do Instagram (60 dias) e atualiza o
segredo IG_ACCESS_TOKEN do repositório.

Só funciona se o segredo opcional GH_PAT existir: é preciso um Personal
Access Token (clássico, escopo `repo`) porque o GITHUB_TOKEN do workflow
não pode gerenciar segredos. Sem GH_PAT o script NÃO chama o refresh
(para não gerar um token novo e perdê-lo) e apenas avisa como renovar
manualmente — veja o README.

Uso:  python scripts/refresh_token.py
Env:  IG_ACCESS_TOKEN (atual), GH_PAT (opcional), GITHUB_REPOSITORY.
"""
import base64
import os
import sys

import requests
from nacl import encoding, public

GRAPH_HOST = "https://graph.instagram.com"
API = "https://api.github.com"


def log(msg):
    print(msg, flush=True)


def main():
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    gh_pat = os.environ.get("GH_PAT", "").strip()
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if not token:
        print("ERRO: segredo IG_ACCESS_TOKEN não configurado.", file=sys.stderr)
        return 1
    if not gh_pat:
        print("AVISO: segredo GH_PAT não configurado — refresh automático "
              "desativado para não gerar um token novo e perdê-lo.",
              file=sys.stderr)
        print("Renove manualmente (ver README, seção 'Renovar o token') "
              "ou crie o segredo GH_PAT (PAT clássico, escopo repo).",
              file=sys.stderr)
        return 1
    if not repo:
        print("ERRO: GITHUB_REPOSITORY não definido.", file=sys.stderr)
        return 1

    log("Renovando o token do Instagram…")
    resp = requests.get(
        f"{GRAPH_HOST}/refresh_access_token",
        params={"grant_type": "ig_refresh_token", "access_token": token},
        timeout=30,
    )
    if resp.status_code != 200:
        print(f"ERRO ao renovar o token: {resp.status_code} {resp.text[:300]}",
              file=sys.stderr)
        return 1
    new_token = resp.json()["access_token"]
    expires_in = resp.json().get("expires_in")
    log(f"Novo token gerado (válido por ~{expires_in // 86400 if expires_in else '?'} dias).")

    headers = {"Authorization": f"Bearer {gh_pat}",
               "Accept": "application/vnd.github+json"}
    key_resp = requests.get(f"{API}/repos/{repo}/actions/secrets/public-key",
                            headers=headers, timeout=30)
    key_resp.raise_for_status()
    key = key_resp.json()
    sealed = public.SealedBox(public.PublicKey(
        base64.b64decode(key["key"]))).encrypt(
        new_token.encode("utf-8"))
    put = requests.put(
        f"{API}/repos/{repo}/actions/secrets/IG_ACCESS_TOKEN",
        headers=headers, timeout=30,
        json={"encrypted_value": base64.b64encode(bytes(sealed)).decode(),
              "key_id": key["key_id"]},
    )
    put.raise_for_status()
    log("Segredo IG_ACCESS_TOKEN atualizado no repositório. ✅")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
