# API / 画面仕様（簡易）

- `GET /`
  - CSVアップロード画面
  - 登録済み測定一覧

- `POST /upload`
  - CSVを受け取り、学校・部活・測定・回答データを保存

- `GET /measurements/<measurement_id>`
  - 測定単位の生徒一覧
  - `?grade=2年` のような学年フィルタ

- `GET /reports/<response_id>`
  - 個人評価レポートHTML
  - Chart.jsで散布図を表示
  - ブラウザ印刷に対応
