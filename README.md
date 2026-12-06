# TA DE BRINCADEIRA — auto-poster 🤡

Publica **1 pôster novo por hora** no Instagram [@tadeb.rincadeira](https://www.instagram.com/tadeb.rincadeira), sozinho, pela API oficial do Meta — sem cartão de aprovação.

A cada hora o workflow:
1. Busca notícia fresca de política/corrupção em rodízio — **Revista Oeste, O Antagonista, Gazeta do Povo e Band** (STF, Câmara, Senado, maracutaias, dinheiro público).
2. Baixa a **foto ORIGINAL da matéria** (og:image ou enclosure do RSS). Sem foto real, pula a notícia — **nunca usa imagem gerada por IA**.
3. Monta o pôster 1080x1350 com a identidade da página (foto real em cima, bloco azul-marinho, selo `TA DE BRINCADEIRA` em amarelo, manchete gigante, crédito da fonte).
4. Publica no feed do Instagram com título forte + descrição da reportagem + fonte + hashtags.
5. Registra tudo em `posted.json` para nunca repetir notícia.

## O que você precisa fazer (só 3 passos)

### 1. Virar a conta em profissional (1 minuto, no celular)
No app do Instagram, na conta @tadeb.rincadeira: **Configurações → Tipo de conta → Mudar para conta profissional** (escolha **Criador de conteúdo**). Conta pessoal **não publica pela API** — o workflow falha com mensagem clara se ainda for pessoal.

### 2. Criar o app no Meta e gerar o token
1. Acesse [developers.facebook.com/apps](https://developers.facebook.com/apps) e clique em **Criar app** (tipo **Outro**).
2. No painel do app, adicione o produto **Instagram** e escolha **Configuração da API com login do Instagram**.
3. Em **Funções do app → Instagram testers**, adicione a conta @tadeb.rincadeira e **aceite o convite dentro do app do Instagram** (Configurações → Permissões de sites → Convites de testador).
4. Gere um token de curta duração e troque por um de longa duração (60 dias):
   - `GET https://graph.instagram.com/access_token?grant_type=ig_exchange_token&client_secret={APP_SECRET}&access_token={TOKEN_CURTO}`
   - O token longo é o que vai para o segredo abaixo. Guarde o **ID da conta do Instagram** também (o número que aparece no Graph API Explorer ou no Meta Accounts Center — é o `IG_USER_ID`).

> Caminho alternativo: se preferir, dá para usar o caminho "via Facebook" (conta do Instagram vinculada a uma Página do Facebook). Este repositório usa o caminho **via login do Instagram**, que **não precisa de Página no Facebook**.

### 3. Colocar os segredos no repositório
Repo → **Settings → Secrets and variables → Actions → New repository secret**:
- `IG_USER_ID` — o ID numérico da conta @tadeb.rincadeira (ex.: `72938938827`)
- `IG_ACCESS_TOKEN` — o token de longa duração gerado no passo 2
- `GH_PAT` — **opcional**, só para o refresh automático do token: um Personal Access Token clássico com escopo `repo` ([crie aqui](https://github.com/settings/tokens)). Sem ele, o workflow de refresh só avisa — veja "Renovar o token".

Pronto. O workflow `post-poster.yml` já está ativo e roda todo início de hora. Para testar na hora, vá em **Actions → Postar pôster no Instagram → Run workflow** (marque `dry_run` para só montar o pôster, sem publicar).

## Renovar o token (a cada ~60 dias)
- **Com `GH_PAT` configurado:** o workflow `refresh-token.yml` roda todo domingo e renova sozinho.
- **Sem `GH_PAT`:** gere um token novo (passo 2.4) e atualize o segredo `IG_ACCESS_TOKEN` no repo. Se o token expirar, o workflow falha com mensagem clara — é só gerar outro.

## Arquivos
| Arquivo | O que faz |
|---|---|
| `.github/workflows/post-poster.yml` | Roda 1x/hora: busca → monta → publica |
| `.github/workflows/refresh-token.yml` | Renova o token 1x/semana (precisa de `GH_PAT`) |
| `scripts/post.py` | O pipeline inteiro (fontes, foto, pôster, publicação) |
| `scripts/build_poster.py` | Monta o pôster 1080x1350 com a identidade da página |
| `scripts/refresh_token.py` | Renova o token e atualiza o segredo no GitHub |
| `posted.json` | Notícias já postadas (o workflow atualiza sozinho) |
| `posters/` | Pôsteres publicados (URL pública via raw.githubusercontent.com) |

## Limitações honestas
- **Stories NÃO dá para automatizar pela API oficial** — só o feed. Os stories continuam manuais (ou pelo Muse).
- **Sem Reels por enquanto** — só pôster estático com foto, como combinado.
- O token do Instagram dura 60 dias — precisa do refresh (automático com `GH_PAT` ou manual).
- Se a conta voltar a ser pessoal, se a senha/2FA mudar ou se o token expirar, a publicação falha — o log do workflow diz o motivo.
- As fotos são das reportagens, com crédito — existe risco de remoção por direito autoral, como em qualquer página de fofoca.
- O GitHub Actions é grátis e ilimitado em repositório **público**. Em repositório privado o plano grátis dá 2.000 min/mês (um workflow horário cabe, mas apertado).
