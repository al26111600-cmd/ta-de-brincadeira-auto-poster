#!/usr/bin/env python3
"""TA DE BRINCADEIRA — busca notícia fresca, monta o pôster e publica
no Instagram pela API oficial do Meta (Instagram API com Instagram Login).

Fluxo de cada execução:
  1. Roda as fontes em rodízio (a menos usada primeiro) e pega a notícia
     mais fresca sobre política/corrupção que ainda não foi postada.
  2. Baixa a FOTO ORIGINAL da matéria (og:image ou enclosure do RSS).
     Sem foto real, a notícia é pulada — NUNCA usa imagem gerada por IA.
  3. Monta o pôster 1080x1350 com a identidade da página.
  4. Sobe o pôster para o repo (commit+push) e espera a URL pública
     responder 200 (raw.githubusercontent.com).
  5. Confere se a conta é profissional; cria o container no Instagram,
     espera ficar pronto e publica.
  6. Registra tudo em posted.json (commit+push).

Segredos (nunca no código): IG_USER_ID, IG_ACCESS_TOKEN.
Uso:  python scripts/post.py [--dry-run]   (dry-run só monta o pôster)
"""
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import feedparser
import requests
from bs4 import BeautifulSoup
from PIL import Image

from build_poster import build as build_poster

REPO_ROOT = Path(__file__).resolve().parent.parent
POSTED_FILE = REPO_ROOT / "posted.json"
POSTERS_DIR = REPO_ROOT / "posters"

GRAPH_VERSION = "v22.0"
GRAPH_HOST = "https://graph.instagram.com"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"}

# ---------------------------------------------------------------- fontes
SOURCES = [
    {
        "name": "Revista Oeste",
        "feeds": [
            "https://revistaoeste.com/politica/feed/",
            "https://revistaoeste.com/feed/",
        ],
        "homepage": "https://revistaoeste.com/politica/",
    },
    {
        "name": "O Antagonista",
        "feeds": ["https://www.oantagonista.com/feed/"],
        "homepage": "https://oantagonista.com.br/",
    },
    {
        "name": "Gazeta do Povo",
        "feeds": [],  # sem RSS público confirmado; lê a capa da editoria
        "homepage": "https://www.gazetadopovo.com.br/republica/",
    },
    {
        "name": "Band",
        "feeds": [],  # sem RSS público confirmado; lê a capa
        "homepage": "https://www.band.uol.com.br/",
    },
]

# Só entra notícia que fale de política/corrupção/dinheiro público.
KEYWORDS = [
    "stf", "supremo", "câmara", "camara", "senado", "senador", "deputado",
    "corrupç", "desvio", "propina", "maracutaia", "esquema", "fraude",
    "inss", "ministro", "congresso", "impeachment", "orçamento",
    "emenda", "dinheiro público", "prisão", "denúncia", "denuncia",
    "pgr", "polícia federal", "operação", "lula", "bolsonaro",
]

TAG_MAP = [
    ("stf", "#stf"), ("supremo", "#stf"),
    ("câmara", "#camara"), ("camara", "#camara"),
    ("senado", "#senado"), ("senador", "#senado"),
    ("deputado", "#camara"), ("congresso", "#congresso"),
    ("inss", "#inss"), ("corrupç", "#corrupcao"),
    ("dinheiro público", "#dinheiropubblico"),
    ("lula", "#lula"), ("bolsonaro", "#bolsonaro"),
    ("pgr", "#pgr"),
]
BASE_TAGS = ["#tadebrincadeira", "#politica", "#corrupcao", "#brasil",
             "#brasilia", "#escandalo"]

MAX_CAPTION = 2200


def log(msg):
    print(f"[{datetime.now(timezone.utc).isoformat()}] {msg}", flush=True)


def norm(text):
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def clean_text(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


JUNK_MARKERS = [
    "Ver esse post no Instagram", "Um post compartilhado",
    "+ Entenda", "Leia também", "Leia mais", "Assine", "Siga o",
    "Siga a", "Confira", "Compartilhe", "Clique aqui",
    "Entenda como funciona",
]


def clean_description(text):
    """Corta o resumo na primeira ocorrência de lixo de feed (embeds,
    caixas de 'leia também', chamadas de assinatura etc.)."""
    text = clean_text(text)
    low = text.lower()
    cut = len(text)
    for marker in JUNK_MARKERS:
        idx = low.find(marker.lower())
        if idx != -1:
            cut = min(cut, idx)
    return text[:cut].strip(" .…-–—")


def trunc(text, n):
    text = (text or "").strip()
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0]
    return cut.rstrip(".,;:") + "…"


def matches_topic(text):
    low = norm(text)
    return any(norm(k) in low for k in KEYWORDS)


def load_posted():
    if POSTED_FILE.exists():
        return json.loads(POSTED_FILE.read_text(encoding="utf-8"))
    return []


def save_posted(items):
    POSTED_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2),
                           encoding="utf-8")


# ------------------------------------------------------------------ foto
def article_image(article_url):
    """Devolve a URL da foto original da matéria (og:image/twitter:image)."""
    try:
        resp = requests.get(article_url, headers=UA, timeout=20)
        resp.raise_for_status()
    except Exception as exc:
        log(f"  ! não consegui ler a matéria {article_url}: {exc}")
        return None
    soup = BeautifulSoup(resp.text, "html.parser")
    for prop in ("og:image", "twitter:image"):
        tag = soup.find("meta", property=prop) or soup.find("meta", attrs={"name": prop})
        if tag and tag.get("content"):
            return urljoin(article_url, tag["content"].strip())
    return None


def download_photo(url, dest):
    """Baixa a foto e valida que é uma imagem real usável. None se falhar."""
    try:
        resp = requests.get(url, headers=UA, timeout=30)
        resp.raise_for_status()
        ctype = resp.headers.get("Content-Type", "")
        if "image" not in ctype:
            log(f"  ! foto não é imagem (Content-Type: {ctype})")
            return None
        dest.write_bytes(resp.content)
        with Image.open(dest) as im:
            im.verify()
        with Image.open(dest) as im:
            w, h = im.size
        if w < 500 or h < 300:
            log(f"  ! foto muito pequena ({w}x{h})")
            return None
        log(f"  foto original baixada: {w}x{h} <- {url}")
        return dest
    except Exception as exc:
        log(f"  ! falha ao baixar foto {url}: {exc}")
        return None


# --------------------------------------------------------------- fontes
def feed_entries(source):
    for feed_url in source["feeds"]:
        try:
            feed = feedparser.parse(feed_url, agent=UA["User-Agent"])
            entries = feed.get("entries", [])
            if entries:
                log(f"  feed OK ({len(entries)} itens): {feed_url}")
                return entries
            log(f"  feed vazio: {feed_url}")
        except Exception as exc:
            log(f"  ! feed falhou {feed_url}: {exc}")
    return []


def entry_image(entry, article_url):
    for media in entry.get("media_content", []) or []:
        if media.get("url"):
            return media["url"]
    for link in entry.get("links", []) or []:
        if link.get("type", "").startswith("image/"):
            return link.get("href")
    return article_image(article_url)


def homepage_entries(source):
    """Fallback: lê a capa e extrai links de matérias do próprio site."""
    try:
        resp = requests.get(source["homepage"], headers=UA, timeout=20)
        resp.raise_for_status()
    except Exception as exc:
        log(f"  ! capa falhou {source['homepage']}: {exc}")
        return []
    soup = BeautifulSoup(resp.text, "html.parser")
    host = urlparse(source["homepage"]).netloc
    seen, out = set(), []
    for a in soup.find_all("a", href=True):
        href = urljoin(source["homepage"], a["href"])
        if urlparse(href).netloc != host:
            continue
        title = clean_text(a.get_text(" "))
        if len(title) < 25 or href in seen:
            continue
        if any(bad in href for bad in ("/assine", "/tag/", "/autor/",
                                       "/categoria/", "#", "/busca")):
            continue
        seen.add(href)
        out.append({"title": title, "link": href, "summary": ""})
        if len(out) >= 15:
            break
    log(f"  capa lida ({len(out)} links): {source['homepage']}")
    return out


def pick_story(posted):
    """Roda as fontes (menos usada primeiro) e devolve a primeira notícia
    fresca, sobre o tema, com foto original baixável."""
    posted_urls = {p.get("url") for p in posted}
    posted_titles = {norm(p.get("titulo", "")) for p in posted}

    def last_use(name):
        times = [p.get("data", "") for p in posted if p.get("fonte") == name]
        return max(times) if times else ""

    for source in sorted(SOURCES, key=lambda s: last_use(s["name"])):
        log(f"Fonte: {source['name']}")
        entries = feed_entries(source) or homepage_entries(source)
        for entry in entries[:12]:
            title = clean_text(entry.get("title", ""))
            link = entry.get("link", "")
            summary = clean_description(
                entry.get("summary", "") or entry.get("description", ""))
            if not title or not link:
                continue
            if link in posted_urls or norm(title) in posted_titles:
                continue
            if not matches_topic(f"{title} {summary}"):
                continue
            log(f"  candidata: {title} ({link})")
            img_url = entry_image(entry, link)
            if not img_url:
                log("  ! sem foto original; pulando")
                continue
            photo = download_photo(img_url, REPO_ROOT / "work_foto.jpg")
            if not photo:
                log("  ! foto inválida; pulando")
                continue
            return {
                "titulo": title, "url": link,
                "descricao": summary or title,
                "fonte": source["name"], "foto": str(photo),
            }
    return None


# --------------------------------------------------------------- pôster
def make_headline(title):
    title = re.sub(r"\s*[|\-–—]\s*(Revista Oeste|O Antagonista|Gazeta do Povo|Band)\s*$",
                   "", title, flags=re.I).strip()
    return trunc(title.upper(), 110)


def make_caption(story):
    tags = list(BASE_TAGS)
    hay = norm(f"{story['titulo']} {story['descricao']}")
    for key, tag in TAG_MAP:
        if norm(key) in hay and tag not in tags:
            tags.append(tag)
    descricao = trunc(story["descricao"], 600)
    caption = (
        "🚨 TÁ DE BRINCADEIRA?! 🚨\n"
        f"{story['titulo']}\n\n"
        f"{descricao}\n\n"
        f"Fonte: {story['fonte']}\n"
        + " ".join(tags)
    )
    return trunc(caption, MAX_CAPTION)


# ------------------------------------------------------------------- git
def git(*args):
    env = dict(os.environ)
    env.setdefault("GIT_AUTHOR_NAME", "github-actions[bot]")
    env.setdefault("GIT_AUTHOR_EMAIL", "github-actions[bot]@users.noreply.github.com")
    env.setdefault("GIT_COMMITTER_NAME", "github-actions[bot]")
    env.setdefault("GIT_COMMITTER_EMAIL", "github-actions[bot]@users.noreply.github.com")
    subprocess.run(["git", *args], cwd=REPO_ROOT, env=env, check=True,
                   capture_output=True, text=True)


def commit_and_push(paths, message):
    git("add", *paths)
    status = subprocess.run(["git", "status", "--porcelain"], cwd=REPO_ROOT,
                            capture_output=True, text=True).stdout.strip()
    if not status:
        log("  nada para commitar")
        return
    git("commit", "-m", message)
    git("push")
    log(f"  commit+push: {message}")


def wait_public_url(url, timeout=300):
    log(f"  aguardando URL pública responder 200: {url}")
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            resp = requests.head(url, headers=UA, timeout=15,
                                 allow_redirects=True)
            if resp.status_code == 200:
                log("  URL pública OK")
                return True
        except Exception:
            pass
        time.sleep(10)
    return False


# -------------------------------------------------------------- instagram
def ig_get(path, token, **params):
    params["access_token"] = token
    resp = requests.get(f"{GRAPH_HOST}/{GRAPH_VERSION}{path}",
                        params=params, timeout=30)
    return resp


def ig_post(path, token, **data):
    data["access_token"] = token
    resp = requests.post(f"{GRAPH_HOST}/{GRAPH_VERSION}{path}",
                         data=data, timeout=60)
    return resp


def publish_instagram(image_url, caption, ig_user_id, token):
    log("  conferindo a conta no Instagram…")
    resp = ig_get(f"/{ig_user_id}", token, fields="username,account_type")
    try:
        info = resp.json()
    except Exception:
        info = {}
    if resp.status_code != 200:
        log(f"  ERRO ao ler a conta: {resp.status_code} {resp.text[:300]}")
        raise SystemExit("ERRO: não consegui validar a conta. "
                         "Confira IG_USER_ID e IG_ACCESS_TOKEN.")
    if (info.get("account_type") or "").upper() == "PERSONAL":
        raise SystemExit(
            "ERRO: a conta @tadeb.rincadeira ainda é PESSOAL. "
            "Converta para conta profissional no app do Instagram "
            "(Configurações → Tipo de conta → Mudar para conta profissional) "
            "e rode o workflow novamente.")
    log(f"  conta OK: @{info.get('username')} ({info.get('account_type')})")

    log("  criando container no Instagram…")
    resp = ig_post(f"/{ig_user_id}/media", token,
                   image_url=image_url, caption=caption)
    if resp.status_code != 200:
        log(f"  ERRO ao criar container: {resp.status_code} {resp.text[:500]}")
        raise SystemExit("ERRO ao criar o container no Instagram.")
    creation_id = resp.json()["id"]
    log(f"  container criado: {creation_id}")

    deadline = time.time() + 180
    while time.time() < deadline:
        resp = ig_get(f"/{creation_id}", token, fields="status_code")
        status = resp.json().get("status_code")
        log(f"  status do container: {status}")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise SystemExit(f"ERRO: Instagram rejeitou a mídia ({status}).")
        time.sleep(10)
    else:
        raise SystemExit("ERRO: container não ficou pronto a tempo.")

    log("  publicando…")
    resp = ig_post(f"/{ig_user_id}/media_publish", token,
                   creation_id=creation_id)
    if resp.status_code != 200:
        log(f"  ERRO ao publicar: {resp.status_code} {resp.text[:500]}")
        raise SystemExit("ERRO ao publicar no Instagram.")
    media_id = resp.json()["id"]
    log(f"  PUBLICADO! media_id={media_id}")
    return media_id


# ------------------------------------------------------------------ main
def main():
    dry_run = "--dry-run" in sys.argv
    ig_user_id = os.environ.get("IG_USER_ID", "").strip()
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()  # dono/repo

    if not dry_run and (not ig_user_id or not token):
        raise SystemExit("ERRO: segredos IG_USER_ID e IG_ACCESS_TOKEN não "
                         "configurados no repositório. Veja o README.")

    posted = load_posted()
    story = pick_story(posted)
    if not story:
        log("NENHUMA NOTÍCIA NOVA com foto original encontrada. Nada postado.")
        return 0

    slug = (
        datetime.now(timezone.utc).strftime("%Y%m%d-%H%M") + "-"
        + hashlib.sha1(story["url"].encode()).hexdigest()[:8]
    )
    poster_path = POSTERS_DIR / f"{slug}.jpg"
    POSTERS_DIR.mkdir(exist_ok=True)

    headline = make_headline(story["titulo"])
    subtitle = trunc(story["descricao"], 100)
    build_poster(story["foto"], headline, subtitle, story["fonte"],
                 str(poster_path))
    log(f"pôster montado: {poster_path}")
    Path(story["foto"]).unlink(missing_ok=True)

    caption = make_caption(story)
    if dry_run:
        log("DRY-RUN: pôster pronto, sem publicar. Legenda seria:")
        print(caption)
        return 0

    if not repo:
        raise SystemExit("ERRO: GITHUB_REPOSITORY não definido.")

    commit_and_push([str(poster_path.relative_to(REPO_ROOT))],
                    f"poster: {slug}")
    branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"],
                            cwd=REPO_ROOT, capture_output=True,
                            text=True).stdout.strip() or "main"
    image_url = (f"https://raw.githubusercontent.com/{repo}/{branch}"
                 f"/posters/{slug}.jpg")
    if not wait_public_url(image_url):
        raise SystemExit("ERRO: a URL pública do pôster não respondeu 200 "
                         "a tempo. Verifique o push.")

    media_id = publish_instagram(image_url, caption, ig_user_id, token)

    posted.append({
        "data": datetime.now(timezone.utc).isoformat(),
        "titulo": story["titulo"],
        "url": story["url"],
        "fonte": story["fonte"],
        "poster": f"posters/{slug}.jpg",
        "media_id": media_id,
    })
    save_posted(posted)
    commit_and_push(["posted.json"], f"registra post: {slug}")
    log("FIM: pôster publicado e registrado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
