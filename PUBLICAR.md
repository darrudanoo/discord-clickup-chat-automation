# Publicar na loja comunitária do Umbrel

Este repositório contém a entrada da loja, o app e os arquivos que constroem uma imagem para Linux AMD64 e ARM64. O catálogo e a imagem precisam estar públicos para o Umbrel instalá-los pela loja.

## Primeira publicação

1. Crie ou escolha o repositório público que será a loja. Use a branch principal do repositório. A estrutura deste pacote deve ficar na raiz dessa branch.
2. Na raiz do pacote, associe o endereço do repositório aos arquivos da loja. No exemplo, substitua `CONTA/REPO` pelo destino. Se a branch padrão tiver outro nome, use `--branch NOMEDABRANCH`.

   ~~~powershell
   py -3 .github/configurar-repositorio.py CONTA/REPO
   ~~~

   No Linux ou macOS, use `python3` no lugar de `py -3`.

3. Envie os arquivos do pacote para essa branch. Inclua a pasta oculta `.github`. Mantenha os tokens e a fila no equipamento em que o app roda.
4. No GitHub, abra **Actions → Validar e publicar imagem → Run workflow** e selecione a branch padrão. O fluxo verifica o projeto, testa um contêiner e publica a imagem versionada no GitHub Container Registry.
5. Na primeira publicação, abra **Packages → nome da imagem → Package settings → Change visibility** e coloque esse pacote em **Public**. O GitHub cria o pacote como privado por padrão. Faça isso apenas para a imagem desta loja.
6. Confirme que a imagem pode ser baixada sem autenticação e teste a instalação num Umbrel. No painel do Umbrel, adicione a URL do repositório em **App Store → ⋯ → Lojas de aplicativos da comunidade**.

[Publicação de imagens no GitHub](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images) · [Visibilidade de pacotes](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility) · [Modelo de loja comunitária](https://github.com/getumbrel/umbrel-community-app-store)

## Publicar por tag

Envie uma tag com a versão do catálogo prefixada por `v` para disparar a publicação. Para a versão 1.0.0, use `git tag v1.0.0` e `git push origin v1.0.0` depois de enviar a branch principal.

## Atualizações

Atualize `version` e as notas em `ponte-discord-clickup/umbrel-app.yml` e a tag da imagem em `ponte-discord-clickup/docker-compose.yml`. Faça commit na branch padrão e execute o fluxo de publicação para essa versão. Após a imagem estar pública, atualize a loja no Umbrel e instale a atualização. Use uma nova versão para cada alteração publicada.

## Validar localmente

Para rodar o app em Docker de desenvolvimento com acesso apenas no próprio computador, use os comandos abaixo a partir da raiz do repositório.

~~~bash
docker build -t ponte-discord-clickup:local ponte-discord-clickup/container
docker run --rm -p 127.0.0.1:8080:8080 -v ponte-local:/data ponte-discord-clickup:local
~~~

Abra `http://localhost:8080`. No Umbrel, o app é servido pelo proxy autenticado. O contêiner local acima usa a interface de loopback e é destinado à validação local.

## Migrar o banco do bot no Windows

Esta etapa é opcional e preserva a fila e o ponto de leitura. Use-a quando quiser continuar exatamente de onde a instalação do Windows parou.

1. Pare o bot do Windows com **Ctrl+C**. Copie da pasta `data` os arquivos SQLite para o servidor por SSH. Copie somente depois de o processo ter parado e mantenha o mesmo nome de arquivo.
2. Instale e abra o app no Umbrel antes de configurar os canais. Com o contêiner ativo, copie o arquivo para `/data/queue/` dentro do contêiner do app e ajuste o proprietário para `1000:1000` e as permissões para `600`. Substitua `arquivo.sqlite3` pelo nome real.

   ~~~bash
   sudo docker cp arquivo.sqlite3 ponte-discord-clickup_web_1:/data/queue/arquivo.sqlite3
   sudo docker exec -u 0 ponte-discord-clickup_web_1 chown 1000:1000 /data/queue/arquivo.sqlite3
   sudo docker exec -u 0 ponte-discord-clickup_web_1 chmod 600 /data/queue/arquivo.sqlite3
   ~~~

3. No painel web, use os mesmos três IDs da instalação anterior e salve. Confira um envio novo. Depois de confirmar a migração, retire cópias intermediárias da fila quando não precisar mais delas.
