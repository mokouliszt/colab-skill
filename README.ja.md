# colab-skill

[English](README.md) | 日本語

Claude（Web / モバイル）や ChatGPT Work のサンドボックス環境から、公式の [Google Colab CLI](https://github.com/googlecolab/google-colab-cli) 経由で **Google Colab** を操作できるようにする Agent Skill です。GPU / TPU ランタイムでのスクリプト・ノートブック実行、ファイルのやりとり、実行ログの取得などをチャットから行えます。

AI のサンドボックス環境ではブラウザを開いてログインできないため、3 通りの認証方法を用意しています。

1. **リモート OAuth 認証**: 認証 URL を開き、表示されたワンタイムコードをチャットに貼り付けます。「使い方 1」を参照してください。
2. **トークン同梱（推奨）**: `auth/token.json` を含めたスキルファイルを作ります。一度アップロードすれば、どのチャットでも使えます。「使い方 2」を参照してください。
3. **チャットに添付**: 「使い方 1」のとおりスキルを登録し、使いたいチャットに `token.json` をアップロードします。1 回だけ使いたいとき向けです。

## 使い方 1: トークンなしで導入（リモート OAuth を利用）

[最新のリリース](https://github.com/mokouliszt/colab-skill/releases/latest)から `colab-skill.skill` をダウンロードし、Claude または ChatGPT にスキルとして登録します。`.zip` しか受け付けないアプリでは、拡張子を変えてください（中身は同じ形式です）。

登録したら「Colab のセッション一覧を見せて」などと頼んでください。初回はエージェントが認証 URL を出すので、ブラウザでログインし、表示されたワンタイムコードを貼り付けます。

## 使い方 2: トークン同梱で導入（自分専用パッケージ・推奨）

1. **Colab CLI のトークンを取得する**（Linux / macOS / WSL の PC。[uv](https://docs.astral.sh/uv/getting-started/installation/) が必要です）:

   ```sh
   uv tool install google-colab-cli
   colab --auth=oauth2 sessions   # ブラウザが開くので一度ログイン
   ```

   トークンが `~/.config/colab-cli/token.json` に保存されます。

   > **PC 環境がない場合（スマホのみ等）:**
   > まず上記「使い方 1」のリモート OAuth で一度認証を通した後、チャット上で「Colabの認証情報を同梱用にエクスポートして」と指示してください。トークンファイルをダウンロードできます。自分専用パッケージの作成まで頼むこともできます。

2. **自分専用パッケージを作成する**（このリポジトリを clone して実行。Python 3 の標準ライブラリのみ使用）:

   ```sh
   python3 .github/scripts/package_skill.py skills/colab-skill \
     --token ~/.config/colab-cli/token.json
   # -> dist/colab-skill-private.skill
   ```

   Google Cloud のプロジェクト ID も入れる場合は、`--project` に続けて自分の ID を指定します（次の節を参照）。

3. **個人の** Claude / ChatGPT アカウントにスキルとして登録します。

   以降はタスクのたびに、エージェントがトークンを権限 `0600` で `~/.config/colab-cli/` に配置します。

## Google Cloud のプロジェクト ID（任意）

`colab new` は、ブラウザ版の Colab では同じ GPU を使えるときでも HTTP 503 で失敗することがあります（[google-colab-cli#282](https://github.com/googlecolab/google-colab-cli/issues/282)）。プロジェクト ID を設定すると、代わりに公式の Colab API でマシンを要求します。API は空きが出るまで待ち、確保できなければ理由を返します。GPU の空き自体が増えるわけではありません。

1. Colab と同じアカウントで [Google Cloud プロジェクトを作成](https://console.cloud.google.com/projectcreate)します。
2. そのプロジェクトで [Colab API](https://console.cloud.google.com/apis/library/colaboratory.googleapis.com) を有効にします。認証情報の作成は不要です。
3. プロジェクト名ではなく**プロジェクト ID** を `package_skill.py` の `--project` に渡すか、チャットでエージェントに伝えます。

ランタイムの利用分は、通常どおり Colab のコンピューティング ユニットから引かれます。プロジェクトに請求先アカウントは不要だったという[利用者の報告](https://github.com/googlecolab/google-colab-cli/issues/282)があります。Google Cloud 側の課金を避けるため、請求先は紐づけないでおいてください。

プロジェクト ID がなければ `colab new` を使います。

## リポジトリ構成

```
skills/colab-skill/
  SKILL.md                        # エージェントへの指示とコマンド一覧
  scripts/install_cli.sh          # Colab CLI の導入と、下記の修正の適用
  scripts/new_session.py          # Colab API または CLI でセッションを作成
  scripts/prepare_auth.py         # 認証ファイルの検証・配置（秘密情報は出力しない）
  scripts/remote_login.py         # 複数ターンにまたがるリモート OAuth
  patches/attach-and-recover.patch
  auth/*.example                  # 雛形。実ファイルは git の管理対象外
.github/scripts/package_skill.py  # .skill ファイルの作成
```

`attach-and-recover.patch` は CLI 0.8.1 に `colab attach` を追加し、作成リクエストが失敗したあとに遅れて割り当てられたマシンも、そのまま使えるようにします。[google-colab-cli#399](https://github.com/googlecolab/google-colab-cli/pull/399) をもとに、ブラウザや別のクライアントが起動したマシンを取り込まないよう変更したものです。CLI に `attach` がすでにある場合や、コードが変わって合わない場合は適用しません。

## リリース

`skills/` 以下の変更を `main` に push すると `.github/workflows/release.yml` が動きます。直前のバージョンを 1 つ上げ（`v0.1` → `v0.2`）、認証情報を含まない `colab-skill.skill` を作成し、変更一覧を付けて公開します。バージョンを指定するときは、Actions タブから `v1.0` のようなタグ名を入力して実行します。リリースせずに push するときは、コミットメッセージに `[skip ci]` を入れます。

## セキュリティに関する注意点

- **リフレッシュトークンの取り扱い**: 同梱するファイルにはリフレッシュトークンが含まれます。トークンがあれば誰でもあなたのアカウントで Colab を実行できてしまうため、トークン入りのパッケージは絶対に他人へ共有・公開したり、公開リポジトリにコミットしたりしないでください。
- **組織・チームアカウントでの公開範囲**: Team や Enterprise などの共有ワークスペースにスキルをアップロードすると、組織内のメンバーにトークンが見えてしまう恐れがあります。アップロード先の公開範囲を事前に確認してください。
- **チャット履歴に残るファイル**: チャット経由でトークンを書き出すと、会話履歴にファイルが残ります。残したくない場合は、ダウンロード後にそのチャットを削除してください。
- **Git コミット前の確認**: `.gitignore` で `auth/` の実ファイルや `*.skill`、`*.zip` を除外設定していますが、念のためコミット前に `git status` で認証ファイルが含まれていないことを確認してください。
- **トークンが漏洩した場合**: 万が一トークンが流出した場合は、Google アカウントの [セキュリティ → サードパーティ製のアプリとサービスへのアクセス権](https://myaccount.google.com/connections) から該当の連携を解除（失効）し、パッケージを作り直してください。

## 動作要件

- Python 3.9 以上（サンドボックス内の補助スクリプト実行用）
- Google Colab CLI（サンドボックス内に未インストールの場合は、エージェントが自動でセットアップします）

## ライセンス

[MIT](LICENSE)。同梱の patch には Apache-2.0 の google-colab-cli のコードが含まれます。詳細は [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) を参照してください。
