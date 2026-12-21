# Tosco Twitch Drops Mine

[Português](README.md) · [English](README.en.md) · [Español](README.es.md) · [Русский](README.ru.md) · [简体中文](README.zh-CN.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Türkçe](README.tr.md) · **日本語**

動画を開かずに使える **Twitch**（twitch.tv）のドロップ採掘ツール。Web パネル、ブラウザでのログイン、複数アカウント対応。

<p align="center"><img src="docs/img/home.png" width="49%" alt="Dashboard"> <img src="docs/img/settings.png" width="49%" alt="Settings"></p>
<p align="center"><img src="docs/img/games.png" width="49%" alt="Games"> <img src="docs/img/inventory.png" width="49%" alt="Inventory"></p>

## ダウンロードして使う（Windows 10/11）

1. [Releases](https://github.com/otosco/tosco-twitch-drops-mine/releases/latest) から **`Tosco-Twitch-Drops-Mine-windows.exe`** をダウンロードします。
2. ダブルクリックすると黒いウィンドウが開き（開いたままにします）、ブラウザにパネルが表示されます。
3. 「Windows によって PC が保護されました」と出たら **詳細情報 → 実行** を選びます（署名なしのため）。

## 初回の使い方

1. **Twitch にログイン** を押し、Twitch の公式ページでログインします（アプリはパスワードを見ません）。
2. **ゲーム → 連携が必要** でゲームアカウントを連携します（Twitch の要件）。
3. **設定** でゲームごとに ⭐ 優先 / 🚫 ブロックを選び、チャンネルを ♥ お気に入りにします。
4. 完了：**採掘キュー** に順番が表示され、◀ ▶ で優先度を変えられます。

## 機能

- シンプルなパネル：ホーム、インベントリ、ゲーム、履歴、設定（自動保存）
- ゲームとチャンネルをカバー画像付きで自動読み込み
- 複数アカウントをワンクリックで切り替え
- 自動更新される Twitch ハッシュ（データのみ）
- 既定ではローカル専用、パスワードは任意
- Discord と ntfy 通知

## ガイド

- [インストールと更新](docs/en/instalacao.md)
- [Twitch ログインと復旧](docs/en/login.md)
- [ゲーム・キャンペーン・インベントリ・履歴](docs/en/jogos.md)
- [パネルのパスワードとリバースプロキシ](docs/en/painel-seguro.md)
- [Discord と ntfy 通知](docs/en/avisos.md)
- [トラブルシューティング](docs/en/problemas.md)

## 正直な注意

- ドロップ用ボットは実際には Twitch 規約に反します。これまで処分されていなくてもリスクはあります。
- ハッシュは古くなることがあります。アプリは自動修正を試みます。
- .exe にはコード署名がありません。

MIT · [docs/MELHORIAS.md](docs/MELHORIAS.md)
