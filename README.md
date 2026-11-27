# Discord para ClickUp no umbrelOS

**Português** · [English](README.en.md)

## Por que criamos esta integração

Queríamos receber avisos de commits, releases, issues, pull requests e outros eventos do GitHub no Chat do ClickUp, onde o time de desenvolvimento já se comunica. Configurar essa entrega direta por webhook no ClickUp era trabalhoso e ainda exigia uma ferramenta intermediária.

O envio do GitHub para um canal do Discord já funcionava bem. Criamos este app para reaproveitar esse fluxo e encaminhar cada mensagem nova do canal do Discord ao Chat do ClickUp. A configuração entre GitHub e Discord define quais eventos chegam ao canal.

**GitHub → Discord → Chat do ClickUp**

## O que o app faz

App para encaminhar mensagens novas de um canal do Discord para um canal do ClickUp Chat. A configuração e o estado da integração ficam no painel web. O serviço acompanha o Discord no Umbrel e guarda a fila no disco local.

## Instalar no Umbrel

1. No umbrelOS, abra **App Store → ⋯ → Lojas de aplicativos da comunidade**.
2. Cole a URL pública deste repositório do GitHub e clique em **Adicionar**. Depois abra a loja **Integrações Ponte**.
3. Localize **Discord para ClickUp** e clique em **Instalar**. Abra o app e use a aba **Manual** para preencher a configuração.
4. Depois de salvar, envie uma mensagem nova no Discord e confira o Chat do ClickUp.

Instale pela conta proprietária do Umbrel. O app é distribuído em uma loja comunitária que você adiciona ao seu equipamento. [Como adicionar uma loja comunitária](https://umbrel.com/support/apps/how-to-add-a-community-app-store)

- [Manual de uso e obtenção dos cinco campos](ponte-discord-clickup/container/manual.md)
- [Instruções para publicar o repositório e a imagem](PUBLICAR.md)

## Telas

As capturas usam dados fictícios.

![Tela inicial de configuração e estado das conexões](ponte-discord-clickup/gallery/01-configuracao.png)

![Painel com a configuração salva e um envio confirmado](ponte-discord-clickup/gallery/02-encaminhamento.png)

![Manual no navegador com os cinco campos da configuração](ponte-discord-clickup/gallery/03-manual.png)

## Funcionamento e dados

- Faça a configuração pela interface web. O proxy do Umbrel fornece o login para o painel e a fila continua mesmo com o navegador fechado.
- O app guarda a configuração e a fila no diretório persistente da instalação. A fila usa um arquivo SQLite para cada combinação de canal de origem, espaço de trabalho e canal de destino. Rotacionar um token com os mesmos IDs reaproveita a fila.
- A API do ClickUp publica pela conta associada ao token. Nos avisos do GitHub, o nome que aparece no corpo vem do autor do cartão e os links do título e dos commits são mantidos.
- Use uma única instância por par de canais. Ao migrar o bot de um PC, pare-o no Windows antes de ativar as conexões no Umbrel. Para preservar o histórico de entrega durante a troca, copie o banco SQLite original seguindo a seção de migração em [PUBLICAR.md](PUBLICAR.md).
