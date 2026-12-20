# 駐車チェック地図 試作版

- index.html: アプリ本体(GitHub Pagesで公開)
- data/t/: 東京23区と市川市の地物データ(0.01度ごとのタイル)。GitHub Actionsが作る
- tools/build_data.py: OSMデータからタイルを作るスクリプト
- data/k/: 標識の規制(駐停車禁止・駐車禁止・時間制限駐車区間・駐車可・停車可)。tools/build_kisei.py がJARTICのオープンデータ(東京都・千葉県)から作る
- .github/workflows/build-data.yml: 関東のOSMデータ(Geofabrik)を取得してタイルを作り、data/t/ を更新する。毎月2日と、スクリプトを変えたときに動く

出典: 地図 OpenFreeMap / © OpenMapTiles / © OpenStreetMap contributors、航空写真 地理院タイル。地物データ © OpenStreetMap contributors (ODbL)。規制データ: 公益財団法人日本道路交通情報センター(JARTIC)「交通規制情報」を加工して作成。
