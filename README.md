# DapDock

USB ストレージとして接続する DAP（デジタルオーディオプレーヤー）を、
ブラウザから管理するためのセルフホスト型ソフトウェアです。Docker で動きます。

![ライブラリ](docs/screenshots/library.png)

- 接続された USB ストレージから DAP を見分け、個体ごとに登録・マウント・アンマウントする
- 個体ごとにニックネーム、色、保存先ディレクトリの構造（パステンプレート）を設定する
- アルバムのジャケットが並ぶ画面から、アルバム単位でデバイスへ転送・更新・削除する
- 楽曲・アルバム・フォルダをドラッグ & ドロップでアップロードし、そのまま DAP へ送る
- 音楽 CD を FLAC（2ch / 44.1 kHz / 16 bit）で取り込み、MusicBrainz から曲名とジャケットを取得する
- タグとアートワーク（アルバム単位・曲単位）を、転送前にも転送後にも編集できる

画面の設計意図は [docs/DESIGN.md](docs/DESIGN.md) にまとめています。

## 画面

スクリーンショットはすべてモックアップデータです（`scripts/demo_seed.py` で再現できます）。

| | |
|---|---|
| ![デバイス表示](docs/screenshots/device.png) | ![転送中](docs/screenshots/transfer.png) |
| **デバイス表示** — 入っていないアルバムは退色。ホバーで青の `+`、編集後に未同期のものは琥珀の `↻` | **転送中** — ジャケットの下端とサイドバー下部に進捗 |
| ![アルバム](docs/screenshots/album.png) | ![編集中](docs/screenshots/album-edit.png) |
| **アルバムのシート** — チップでデバイスごとに転送・更新・取り除き | **編集** — 文字のまま書き換え、離れた時点で保存 |
| ![デバイス設定](docs/screenshots/device-settings.png) | ![CD](docs/screenshots/cd.png) |
| **デバイス設定** — 色、容量、パステンプレートとそのプレビュー | **CD** — MusicBrainz の候補を切り替えて確認 |
| ![CD 取り込み中](docs/screenshots/cd-ripping.png) | ![ダーク](docs/screenshots/album-dark.png) |
| **CD 取り込み中** — 現在の曲を強調、済んだ曲の時間が緑に | **ダークモード** — OS の設定に従う |

<img src="docs/screenshots/mobile.png" width="260" alt="スマートフォン">

## 起動

```sh
docker compose up -d --build
```

ブラウザで `http://<ホスト>:8080` を開きます。ライブラリとデータベースは `./data` に保存されます。

### コンテナに与える権限

USB ストレージのマウントと光学ドライブの読み取りには、ホストのデバイスへのアクセスが必要です。
`compose.yaml` は簡単さを優先して `privileged: true` と `/dev` のバインドを使っています。
権限を絞りたい場合は、次のように置き換えられます（ホストによっては AppArmor の調整も必要です）。

```yaml
    cap_add: [SYS_ADMIN]
    device_cgroup_rules:
      - "b 8:* rmw"     # SCSI ディスク（USB マスストレージ）
      - "b 11:* rmw"    # 光学ドライブ
    security_opt: ["apparmor:unconfined"]
```

マウントはコンテナの中で行われ、ホスト側には見えません。ホスト側の自動マウント（デスクトップ環境の
automount など）が同じボリュームを先にマウントしていると、DapDock からは書き込めないことがあります。

### 環境変数

| 変数 | 既定値 | 内容 |
|---|---|---|
| `DAPDOCK_DATA` | `/data` | ライブラリとデータベースの置き場所 |
| `DAPDOCK_MOUNT_ROOT` | `/mnt/dap` | DAP をマウントするディレクトリ |
| `DAPDOCK_CD_DEVICE` | `/dev/sr0` | 光学ドライブ。空にすると CD 機能を無効化 |
| `DAPDOCK_MB_CONTACT` | `self-hosted` | MusicBrainz に送る User-Agent の連絡先欄 |
| `DAPDOCK_OFFLINE` | （空） | 何か値を入れると、オンライン検索をすべて止める |
| `DAPDOCK_SCAN_INTERVAL` | `2` | USB の検出間隔（秒） |
| `DAPDOCK_FAKE_DEVICES` | （空） | 開発用。カンマ区切りのディレクトリを USB ボリュームとして扱う |

## 使い方

| したいこと | 操作 |
|---|---|
| DAP を登録する | 差し込むとサイドバーに破線の輪で現れる。押すと登録され、設定が開く |
| マウント / 取り外し | サイドバーの項目にホバーして右端のアイコン。登録済みの機器は既定で自動マウント |
| 保存先の構造を変える | デバイスの設定で、ルートとテンプレートを編集。下に実際のパスが出る |
| 曲を追加する | 画面のどこかへファイルやフォルダをドロップ、または右上の `+`（Shift+クリックでフォルダ選択） |
| 追加してすぐ DAP に送る | サイドバーのデバイスへ直接ドロップ |
| アルバムを DAP に送る | デバイスを選び、ジャケットにホバーして `+`。またはジャケットをデバイスへドラッグ |
| 情報を直す | ジャケットを押してシートを開き、文字をそのまま書き換える。離れた時点で保存 |
| ジャケットを変える | シートのジャケットに画像をドロップ / 貼り付け / 選択 / オンライン検索 |
| 編集を DAP に反映 | 琥珀色の `↻` を押す |
| CD を取り込む | CD を入れてサイドバーの円盤を押し、内容を確認して「取り込む」 |

### パステンプレート

`{albumartist}` `{album}` `{artist}` `{title}` `{year}` `{genre}` `{disc}` `{track}` `{discprefix}`
が使えます。`{track:02}` のように Python の書式指定も使えます。
`{discprefix}` は複数枚組のときだけ `2-` のように展開されます。
FAT/exFAT で使えない文字は `_` に置き換えられます。

既定値: `Music` / `{albumartist}/{album}/{discprefix}{track:02} {title}`

## 仕組み

```
app/
  main.py      HTTP API と静的ファイル配信（FastAPI）
  devices.py   lsblk + sysfs による USB ボリュームの検出、個体識別、mount/umount
  library.py   ライブラリ（音声・タグ・アートワーク）、パステンプレート
  transfer.py  DAP へのコピーと削除（.part 経由の書き込み、旧ファイルの掃除）
  cd.py        ioctl による TOC 読み取り、MusicBrainz Disc ID、cdparanoia + ffmpeg
  online.py    MusicBrainz / Cover Art Archive / iTunes Search API
  jobs.py      デバイスごと・ドライブごとの直列ジョブキュー
web/           ビルド工程のない素の HTML / CSS / JS
```

- **個体の識別**: USB のシリアル番号とファイルシステムの UUID の組で識別します。内蔵メモリと
  microSD を持つ DAP は 2 つのボリュームとして現れ、それぞれ登録できます。
  メーカー・モデルは USB ディスクリプタ（sysfs）から、無ければ SCSI の情報、USB ベンダー ID の順で取ります。
- **ライブラリが正本**: アップロード・取り込みした音声はサーバー側に保存し、編集のたびにファイル内のタグを
  書き直します。DAP への転送はそのコピーで、`cover.jpg`（ベースライン JPEG、最大 1000px）も同じフォルダに置きます。
- **CD**: ドライブの TOC から MusicBrainz の Disc ID を自前で計算し（libdiscid と同じ算法）、
  照会は裏で行います。取り込みは `cdparanoia` で WAV にし、`ffmpeg` で FLAC（2ch / 44.1 kHz / 16 bit、
  圧縮レベル 8）に変換します。

## 開発

```sh
pip install -r requirements.txt
mkdir -p /tmp/dap1 /tmp/dap2
DAPDOCK_DATA=./data DAPDOCK_MOUNT_ROOT=/tmp/mnt DAPDOCK_FAKE_DEVICES=/tmp/dap1,/tmp/dap2 \
  uvicorn app.main:app --reload --port 8080
```

別の端末で `python scripts/demo_seed.py http://localhost:8080` を実行すると、
スクリーンショットと同じモックアップデータ（アルバム 14 枚、デバイス 2 台、同期済み・要更新・未転送の各状態）が入ります。

`DAPDOCK_FAKE_DEVICES` に渡したディレクトリに `.fake-device.json`
（`{"vendor": "Sony", "model": "NW-A306", "label": "WALKMAN"}`）を置くと、その名前で現れます。
