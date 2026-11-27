# Manual de uso

O **Discord para ClickUp** acompanha um canal de texto de um servidor do Discord e encaminha as mensagens novas a um canal do Chat do ClickUp. O Umbrel mantém o serviço em execução após você fechar o navegador.

## Os cinco campos da configuração

| Serviço | Campo | Onde obter | Para que serve |
| --- | --- | --- | --- |
| Discord | **Token do bot** · `discord_token` | Portal de Desenvolvedores → seu aplicativo → **Bot** → **Token** | Autentica a conexão do bot com o Discord. |
| Discord | **ID do canal** · `discord_channel_id` | Clique com o botão direito no canal → **Copiar ID do canal** | Define de qual canal o app recebe as mensagens. |
| ClickUp | **Token pessoal** · `clickup_token` | Avatar → **Configurações** → **Aplicativos** → **Token de API** | Autoriza o app a publicar como a conta que gerou o token. |
| ClickUp | **ID do espaço de trabalho** · `clickup_workspace_id` | O número logo após `app.clickup.com/`, ao abrir seu Chat | Identifica o espaço de trabalho que contém o Chat. |
| ClickUp | **ID do canal do Chat** · `clickup_channel_id` | Referência **Listar canais** da API → campo `id` ao lado do nome do canal | Seleciona em qual Chat as mensagens serão publicadas. |

## 1. Prepare o Discord

1. Abra o [Portal de Desenvolvedores do Discord](https://discord.com/developers/applications), crie um aplicativo e abra **Bot**.
2. Em **Intenções de gateway privilegiadas**, ative **Intenção de conteúdo da mensagem** e salve. Esse acesso permite ler o texto das mensagens.
3. Na seção **Token**, copie o token do bot. Se for gerar um novo, use **Redefinir token**. Redefinir invalida o token anterior.
4. No menu **Instalação**, use **Instalação de guilda**. Em **Link de instalação**, selecione **Link fornecido pelo Discord**. Adicione o escopo `bot`. Em **Permissões**, marque **Ver canais** e **Ver histórico de mensagens**, depois salve.
5. Abra o link de instalação, selecione **Adicionar a um servidor**, escolha seu servidor e autorize. O bot precisa das permissões **Ver canais** e **Ver histórico de mensagens** no canal de origem. Se o canal for privado, confira as permissões diretamente no canal.
6. No cliente Discord, abra **Configurações do usuário → Avançado** e ligue o **Modo desenvolvedor**. Clique com o botão direito no canal e escolha **Copiar ID do canal**.

[Guia de instalação de bots do Discord](https://docs.discord.com/developers/quick-start/getting-started) · [Permissões de leitura do canal](https://docs.discord.com/developers/resources/message#get-channel-messages)

## 2. Prepare o ClickUp

1. No navegador, entre com uma conta que pode escrever no Chat de destino. Clique no avatar e abra **Configurações → Aplicativos → Token de API**. Gere um token se ainda não houver um e copie o valor.
2. Abra o Chat de destino e olhe o endereço. Em um exemplo como `app.clickup.com/12345678/…`, o ID do espaço de trabalho é `12345678`.
3. Abra a referência oficial [Listar canais do ClickUp](https://developer.clickup.com/reference/getchatchannels). No campo `workspace_id`, digite o número do passo anterior. Em **Authorization**, use o token pessoal do ClickUp, exatamente como você o copiou.
4. Clique em **Try It!** (Testar). Na resposta, procure pelo nome do Chat e copie o valor do campo `id` que aparece junto dele. Se precisar, aumente `limit` para 100 ou continue na próxima página com o cursor indicado na resposta.

[Como gerar um token no ClickUp](https://developer.clickup.com/docs/authentication) · [Onde achar o ID do espaço de trabalho](https://help.clickup.com/hc/en-us/articles/6310502590487-Create-a-new-Workspace#locate-your-workspace-id)

## 3. Salve e faça um teste

1. Abra **Configuração**, cole os cinco valores e clique em **Salvar configuração**. Guarde os tokens no app. Ao voltar a essa tela, os campos secretos aparecem em branco. Deixe-os em branco para manter os tokens já salvos ou preencha-os para substituí-los.
2. Aguarde **Canal do Discord monitorado**. Envie uma mensagem nova no canal de origem. Quando ela aparecer no ClickUp, o painel terá confirmado as duas pontas.
3. Deixe o Umbrel ligado e com acesso à internet. A primeira configuração começa a acompanhar a partir daquele momento. Nos reinícios seguintes o app consulta o histórico disponível e continua a fila.

Use **Exigir login do Umbrel** nas configurações do app. As credenciais ficam no disco do Umbrel, então compartilhe o acesso ao painel e aos backups apenas com quem administra a integração.

## Se uma mensagem não chegar

- **Origem com erro:** confirme o ID do canal, a instalação do bot no servidor, a intenção de conteúdo da mensagem e as permissões no canal.
- **ClickUp com erro de acesso:** confira os dois IDs, valide o token e verifique se a conta consegue postar no canal.
- **Reenvio pendente:** o app guarda a mensagem na fila e tenta novamente. Se o ClickUp gravar uma mensagem e a conexão cair antes da confirmação, uma nova tentativa pode gerar uma cópia.

A integração acompanha um canal por configuração. Tópicos do Discord têm IDs próprios. Anexos seguem como links que podem expirar. Alterações ou exclusões de mensagens já encaminhadas não são sincronizadas.
