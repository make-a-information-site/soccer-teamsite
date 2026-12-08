# Instagram リール自動投稿（船橋パレタ）

`posts.json` に「いつ・どの動画を・どのキャプションで」を書いておくと、
GitHub Actions が毎時チェックして、公開時刻を過ぎたリールを自動で投稿します。

## ファイル構成

```
soccer-teamsite/            ← 既存のサイトのリポジトリにそのまま追加
├── post_reel.py            投稿スクリプト
├── posts.json              投稿予定リスト
├── reels/                  動画（.mp4）とカバー画像を置く
└── .github/workflows/post-reels.yml
```

動画は GitHub Pages で公開され、Instagram はその URL から動画を取りに来ます。

## 準備（最初に1回だけ）

1. **Instagram をプロアカウントにする**
   アプリの設定 →「アカウントの種類とツール」→ ビジネスかクリエイターに切り替える。

2. **Meta for Developers でアプリを作る**
   - https://developers.facebook.com/ でアプリを作成し、「Instagram」の製品を追加する
   - 「Instagram ログインによる API 設定」で自分の Instagram アカウントを追加する
   - 権限 `instagram_business_basic` と `instagram_business_content_publish` を付ける
   - アクセストークンを発行する（長期トークン、有効期限60日）
   - 画面に出る Instagram の **ユーザーID** も控えておく

3. **GitHub に設定を登録する**
   リポジトリの Settings → Secrets and variables → Actions で次を登録する。

   | 種類 | 名前 | 値 |
   |---|---|---|
   | Secret | `IG_USER_ID` | Instagram のユーザーID |
   | Secret | `IG_ACCESS_TOKEN` | 長期アクセストークン |
   | Variable | `VIDEO_BASE_URL` | `https://make-a-information-site.github.io/soccer-teamsite/` |

4. **動作確認**
   Actions タブ →「Instagram リール自動投稿」→ Run workflow で
   `投稿せずに確認だけする` にチェックを入れて実行する。

## 使い方（毎回）

1. 動画を `reels/` に入れる（縦 9:16、MP4、H.264、3秒〜90秒程度）
2. `posts.json` に1件追加する

```json
{
  "id": "2027-01-slots",
  "publish_at": "2027-01-08T19:00:00+09:00",
  "video": "reels/slots-january.mp4",
  "cover": "reels/slots-january-cover.jpg",
  "caption": "【1月の練習試合 空き枠あります】..."
}
```

3. push する。指定時刻の次の毎時5分ごろに投稿されます。

投稿後は `posts.json` に `posted_at` と `permalink` が書き込まれます。
失敗したときは `last_error` に理由が残り、次の実行で再挑戦します。
止めたい投稿には `"skip": true` を付けてください。

## 注意

- **トークンの期限は60日**です。期限が切れる前に更新して、Secret を書き換えてください。
  更新は次の URL をブラウザで開くだけです（`...` を今のトークンに置き換える）。
  `https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token&access_token=...`
- 音源は API では付けられません。BGM は動画に入れておきます。著作権に問題のない音源を使ってください。
- 動画を push してから GitHub Pages に反映されるまで数分かかります。公開時刻は push の30分以上あとにしておくと安全です。
- GitHub の定期実行は混雑時に数分〜数十分遅れることがあります。
- 動画は公開リポジトリに置かれます。見られて困る映像は入れないでください。
