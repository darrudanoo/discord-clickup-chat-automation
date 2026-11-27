# Discord to ClickUp for umbrelOS

[Português](README.md) · **English**

## Why we built this

We wanted updates about commits, releases, issues, pull requests, and other GitHub events to reach ClickUp Chat, where our developers already communicate. Setting up direct webhook delivery to ClickUp Chat was cumbersome and still required an intermediary tool.

GitHub was already sending those updates reliably to a Discord channel. We built this app to reuse that setup and forward each new message from the Discord channel to ClickUp Chat. The GitHub-to-Discord configuration determines which events reach the channel.

**GitHub → Discord → ClickUp Chat**

## What the app does

The app forwards new messages from a Discord channel to a ClickUp Chat channel. Use the web dashboard to configure the integration and check its status. The service runs on your Umbrel and saves the message queue to local storage.

## Install on Umbrel

1. In umbrelOS, open **App Store → ⋯ → Community App Stores**.
2. Paste the public URL of this GitHub repository and click **Add**. Then open the **Integrações Ponte** store.
3. Find **Discord para ClickUp** and click **Install**. Open the app and use the **Manual** tab to complete the setup.
4. After saving, send a new message in Discord and check the destination in ClickUp Chat.

Install the app from the Umbrel owner account. It is distributed through a community app store that you add to your device. [How to add a community app store](https://umbrel.com/support/apps/how-to-add-a-community-app-store)

- [User guide and where to find the five settings (Portuguese)](ponte-discord-clickup/container/manual.md)
- [How to publish the repository and container image (Portuguese)](PUBLICAR.md)

## Screenshots

The screenshots use example data.

![Initial setup and connection status](ponte-discord-clickup/gallery/01-configuracao.png)

![Dashboard after saving the settings and confirming delivery](ponte-discord-clickup/gallery/02-encaminhamento.png)

![In-app manual explaining the five settings](ponte-discord-clickup/gallery/03-manual.png)

## How it works and where data is stored

- Configure the app in the web dashboard. The Umbrel proxy handles sign-in, and the queue continues running after you close the browser.
- The app saves its settings and queue in the installation's persistent data directory. The queue uses one SQLite file per combination of source channel, workspace, and destination channel. Rotating a token with the same IDs preserves the queue.
- The ClickUp API posts as the account associated with the token. For GitHub notifications, the name in the message comes from the author of the embedded card, and the title and commit links are preserved.
- Run one instance per pair of channels. When migrating from a PC, stop the bot on Windows before enabling the connections on Umbrel. To preserve delivery history during the move, copy the original SQLite database as described in the migration section of the [publishing guide](PUBLICAR.md).
