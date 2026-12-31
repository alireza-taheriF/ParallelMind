<p align="center"><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.es.md">Español</a> · <a href="README.fa.md">فارسی</a> · <a href="README.ja.md">日本語</a></p>

![ParallelMind](docs/assets/banner.svg)

# ParallelMind

**AI エージェントに一度指示を出すだけで、数千件の処理をまとめて実行できます。**

何を調べ、どの結果を採用するかはエージェントが判断します。ParallelMind は独立した処理を並行して進め、必要な項目だけを返します。Python 3.11 以降で動作し、ローカル実行にモデルの API キーは不要です。

![待ち時間を模擬した二つのミッション](docs/assets/terminal.gif)

## 実測結果

[100 件のデータを使った MCP テスト](reports/v06/host.jsonl)では、100 回に分けても 1 回にまとめても、上位 20 件の ID と順序は同じでした。送受信したデータ量の中央値は 127,982 バイトから 5,537 バイトになりました。モデルの利用枠への影響は未測定です。

![ローカル HTTP リクエストの所要時間](docs/assets/http.svg)

[ローカルでの比較](reports/v06/README.md)では、同時実行数が 8 のときに所要時間の中央値が最小でした。単純な数値計算では Python のループが最速でした。

## 開発版を試す

Git と [uv](https://docs.astral.sh/uv/) を用意し、次のコマンドを実行します。
~~~sh
git clone -b v0.6/universal-parallel-execution https://github.com/alireza-taheriF/ParallelMind.git
cd ParallelMind
uv sync --locked
uv run parallelmind demo --live
uv run parallelmind run examples/batch.json
~~~

## MCP 接続と使用例

標準入出力に対応したクライアントから `uv run parallelmind mcp` を起動します。公式 Python クライアントで動作を確認しました。ChatGPT、Codex、Claude Code、Cursor、Gemini CLI での動作は未確認です。[設定と確認方法](docs/clients.md)

[依存関係のある処理](mission.json)、[入れ子のデータの絞り込み](examples/batch.json)、[数値範囲の集計](examples/range.json)を試せます。必要な列を選び、結果をページ単位で受け取ることでモデルへの入力を抑えます。

![処理の流れ](docs/assets/architecture.svg)

[求人検索](docs/sources.md)では企業の所在地と応募可能地域を区別します。今回の調査では、給与を含む全条件を確認できた求人は 0 件でした。応募は行いません。

## 自己ホストと制限事項

[招待制の試験環境](docs/gateway.md)は最大 4 人までで、利用者ごとにデータベースと認証情報を分けます。所有者のキーを共有しないでください。永続カーソルは数値範囲に限られます。一般登録には対応していません。

[セキュリティ](SECURITY.md) · [今後の計画](ROADMAP.md) · [開発への参加](CONTRIBUTING.md) · [MIT ライセンス](LICENSE)

役に立ったら GitHub でスターを付け、再現できる活用例を教えてください。
