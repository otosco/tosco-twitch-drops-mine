"""Gera tosco_drops/static/i18n.json a partir de packaging/i18n_table.txt (+ padrões abaixo).
Uso: python packaging/build_i18n.py"""
import json
from pathlib import Path

root = Path(__file__).resolve().parent.parent
LANGS = ["en", "es", "ru", "zh-CN", "de", "fr", "tr", "ja"]
exact = {l: {} for l in LANGS}
for n, line in enumerate((root / "packaging" / "i18n_table.txt").read_text("utf8").splitlines(), 1):
    if not line.strip() or line.startswith("#"):
        continue
    cols = line.split("|")
    if len(cols) != 9:
        raise SystemExit(f"linha {n}: esperado 9 colunas, veio {len(cols)}: {line[:60]}")
    for l, t in zip(LANGS, cols[1:]):
        exact[l][cols[0]] = t

# (regex em português, [modelo por idioma na ordem LANGS]) — $1, $2… = grupos capturados
P = [
 (r"^(\d+) min restantes$", ["$1 min left","$1 min restantes","осталось $1 мин","剩余 $1 分钟","noch $1 Min.","$1 min restantes","$1 dk kaldı","残り$1分"]),
 (r"^(\d+)h (\d+)min restantes$", ["$1h $2min left","$1 h $2 min restantes","осталось $1 ч $2 мин","剩余 $1 小时 $2 分钟","noch $1 Std. $2 Min.","$1 h $2 min restantes","$1 sa $2 dk kaldı","残り$1時間$2分"]),
 (r"^(\d+)% de (\d+) min$", ["$1% of $2 min","$1% de $2 min","$1% из $2 мин","$1%（共 $2 分钟）","$1% von $2 Min.","$1 % sur $2 min","$1% / $2 dk","$1% / $2分"]),
 (r"^(\d+) drops · até (\S+)$", ["$1 drops · until $2","$1 drops · hasta $2","$1 дропов · до $2","$1 个掉宝 · 截至 $2","$1 Drops · bis $2","$1 drops · jusqu'au $2","$1 drop · $2 tarihine kadar","$1 ドロップ · $2 まで"]),
 (r"^(\d+) drops · (.+)$", ["$1 drops · $2","$1 drops · $2","$1 дропов · $2","$1 个掉宝 · $2","$1 Drops · $2","$1 drops · $2","$1 drop · $2","$1 ドロップ · $2"]),
 (r"^1 jogo: (.*)$", ["1 game: $1","1 juego: $1","1 игра: $1","1 个游戏：$1","1 Spiel: $1","1 jeu : $1","1 oyun: $1","1 ゲーム：$1"]),
 (r"^(\d+) jogos: (.*)$", ["$1 games: $2","$1 juegos: $2","$1 игр: $2","$1 个游戏：$2","$1 Spiele: $2","$1 jeux : $2","$1 oyun: $2","$1 ゲーム：$2"]),
 (r"^⏱ (.+) no total$", ["⏱ $1 total","⏱ $1 en total","⏱ $1 всего","⏱ 共 $1","⏱ $1 insgesamt","⏱ $1 au total","⏱ toplam $1","⏱ 合計 $1"]),
 (r"^(\d+) campanhas ativas carregadas$", ["$1 active campaigns loaded","$1 campañas activas cargadas","Загружено активных кампаний: $1","已加载 $1 个活动","$1 aktive Kampagnen geladen","$1 campagnes actives chargées","$1 etkin kampanya yüklendi","$1 件のキャンペーンを読み込みました"]),
 (r"^(\d+) campanhas ativas na Twitch, carregando detalhes…$", ["$1 active campaigns on Twitch, loading details…","$1 campañas activas en Twitch, cargando detalles…","$1 активных кампаний на Twitch, загружаю детали…","Twitch 上有 $1 个活动，正在加载详情…","$1 aktive Kampagnen auf Twitch, Details werden geladen…","$1 campagnes actives sur Twitch, chargement des détails…","Twitch'te $1 etkin kampanya var, ayrıntılar yükleniyor…","Twitch に $1 件のキャンペーン、詳細を読み込み中…"]),
 (r"^(\d+) campanhas, (\d+) com conta vinculada$", ["$1 campaigns, $2 with linked account","$1 campañas, $2 con cuenta vinculada","$1 кампаний, $2 с привязанным аккаунтом","$1 个活动，$2 个已绑定账号","$1 Kampagnen, $2 mit verknüpftem Konto","$1 campagnes, $2 avec compte lié","$1 kampanya, $2 hesabı bağlı","$1 件中 $2 件が連携済み"]),
 (r"^(.*)Posso minerar \((\d+)\)$", ["$1Can mine ($2)","$1Puedo minar ($2)","$1Могу майнить ($2)","$1可挖取 ($2)","$1Kann ich minen ($2)","$1Je peux miner ($2)","$1Kazabilirim ($2)","$1採掘できる ($2)"]),
 (r"^(.*)Precisa vincular \((\d+)\)$", ["$1Needs linking ($2)","$1Requiere vincular ($2)","$1Нужна привязка ($2)","$1需要绑定 ($2)","$1Verknüpfung nötig ($2)","$1À lier ($2)","$1Bağlanmalı ($2)","$1連携が必要 ($2)"]),
 (r"^Todos \((\d+)\)$", ["All ($1)","Todos ($1)","Все ($1)","全部 ($1)","Alle ($1)","Tous ($1)","Tümü ($1)","すべて ($1)"]),
 (r"^Todas \((\d+)\)$", ["All ($1)","Todas ($1)","Все ($1)","全部 ($1)","Alle ($1)","Toutes ($1)","Tümü ($1)","すべて ($1)"]),
 (r"^Em andamento \((\d+)\)$", ["In progress ($1)","En curso ($1)","В процессе ($1)","进行中 ($1)","Laufend ($1)","En cours ($1)","Devam eden ($1)","進行中 ($1)"]),
 (r"^Com resgates \((\d+)\)$", ["With claims ($1)","Con canjes ($1)","С наградами ($1)","有领取 ($1)","Mit Einlösungen ($1)","Avec récupérations ($1)","Alınanlarla ($1)","受け取りあり ($1)"]),
 (r"^⛏ Minerando (.+) em (\S+) \((\d+) viewers\)$", ["⛏ Mining $1 on $2 ($3 viewers)","⛏ Minando $1 en $2 ($3 espectadores)","⛏ Майнинг $1 на $2 ($3 зрителей)","⛏ 正在 $2 挖取 $1（$3 观众）","⛏ Minen von $1 bei $2 ($3 Zuschauer)","⛏ Minage de $1 sur $2 ($3 spectateurs)","⛏ $2 kanalında $1 kazılıyor ($3 izleyici)","⛏ $2 で $1 を採掘中（視聴者 $3 人）"]),
 (r"^respondeu (\d+) em (\d+) ms$", ["responded $1 in $2 ms","respondió $1 en $2 ms","ответ $1 за $2 мс","响应 $1，用时 $2 毫秒","antwortete $1 in $2 ms","a répondu $1 en $2 ms","$1 yanıtı, $2 ms","$1 を $2 ms で応答"]),
 (r"^token válido \((\d+) ms\)$", ["token valid ($1 ms)","token válido ($1 ms)","токен действителен ($1 мс)","令牌有效（$1 毫秒）","Token gültig ($1 ms)","jeton valide ($1 ms)","token geçerli ($1 ms)","トークン有効（$1 ms）"]),
 (r"^manifesto de (.+), (\d+) operações$", ["manifest from $1, $2 operations","manifiesto de $1, $2 operaciones","манифест от $1, операций: $2","清单日期 $1，$2 个操作","Manifest vom $1, $2 Operationen","manifeste du $1, $2 opérations","$1 tarihli manifest, $2 işlem","$1 のマニフェスト、$2 件の操作"]),
 (r"^(.+) \(gravável, (\d+) MB livres\)$", ["$1 (writable, $2 MB free)","$1 (escribible, $2 MB libres)","$1 (доступна для записи, свободно $2 МБ)","$1（可写，剩余 $2 MB）","$1 (beschreibbar, $2 MB frei)","$1 (accessible en écriture, $2 Mo libres)","$1 (yazılabilir, $2 MB boş)","$1（書き込み可、空き $2 MB）"]),
 (r"^Conta «(.+)» · login$", ["Account «$1» · login","Cuenta «$1» · inicio de sesión","Аккаунт «$1» · вход","账号「$1」· 登录","Konto «$1» · Login","Compte «$1» · connexion","Hesap «$1» · giriş","アカウント「$1」· ログイン"]),
 (r"^Conta «(.+)» · jogos$", ["Account «$1» · games","Cuenta «$1» · juegos","Аккаунт «$1» · игры","账号「$1」· 游戏","Konto «$1» · Spiele","Compte «$1» · jeux","Hesap «$1» · oyunlar","アカウント「$1」· ゲーム"]),
 (r"^Conta «(.+)» · estado$", ["Account «$1» · status","Cuenta «$1» · estado","Аккаунт «$1» · состояние","账号「$1」· 状态","Konto «$1» · Status","Compte «$1» · état","Hesap «$1» · durum","アカウント「$1」· 状態"]),
 (r"^Conta «(.+)» desconectada$", ["Account «$1» disconnected","Cuenta «$1» desconectada","Аккаунт «$1» отключён","账号「$1」已断开","Konto «$1» getrennt","Compte «$1» déconnecté","Hesap «$1» bağlantısı koptu","アカウント「$1」が切断されました"]),
 (r"^«(.+)»: o progresso não anda há (\d+) min$", ["«$1»: progress has not moved for $2 min","«$1»: el progreso no avanza desde hace $2 min","«$1»: прогресс не двигается уже $2 мин","「$1」：进度已 $2 分钟没有变化","«$1»: Fortschritt steht seit $2 Min.","«$1» : la progression n'avance plus depuis $2 min","«$1»: ilerleme $2 dk'dır ilerlemiyor","「$1」：進捗が $2 分間止まっています"]),
 (r"^«(.+)»: nenhum canal ao vivo com drops$", ["«$1»: no live channel with drops","«$1»: ningún canal en directo con drops","«$1»: нет каналов в эфире с дропами","「$1」：没有带掉宝的直播频道","«$1»: kein Live-Kanal mit Drops","«$1» : aucune chaîne en direct avec des drops","«$1»: drop'lu canlı kanal yok","「$1」：ドロップ付きの配信がありません"]),
 (r"^«(.+)»: a Twitch pediu verificação anti-bot$", ["«$1»: Twitch asked for anti-bot verification","«$1»: Twitch pidió verificación antibot","«$1»: Twitch запросил проверку на бота","「$1」：Twitch 要求人机验证","«$1»: Twitch verlangt Anti-Bot-Prüfung","«$1» : Twitch a demandé une vérification anti-bot","«$1»: Twitch bot doğrulaması istedi","「$1」：Twitch がボット確認を求めました"]),
 (r"^/ (\d+) minutos$", ["/ $1 minutes","/ $1 minutos","/ $1 минут","/ $1 分钟","/ $1 Minuten","/ $1 minutes","/ $1 dakika","/ $1 分"]),
 (r"^(\S+) espectadores$", ["$1 viewers","$1 espectadores","$1 зрителей","$1 位观众","$1 Zuschauer","$1 spectateurs","$1 izleyici","視聴者 $1 人"]),
 (r"^Troca manual: indo para (.+)$", ["Manual switch: going to $1","Cambio manual: yendo a $1","Ручное переключение: $1","手动切换：前往 $1","Manueller Wechsel: zu $1","Changement manuel : vers $1","Manuel geçiş: $1 kanalına","手動切替：$1 へ"]),
 (r"^(.+) · assistindo (.+)$", ["$1 · watching $2","$1 · viendo $2","$1 · смотрит $2","$1 · 正在观看 $2","$1 · sieht $2 an","$1 · regarde $2","$1 · $2 izliyor","$1 · $2 を視聴中"]),
 (r"^(.+) caiu/offline, trocando de canal$", ["$1 went offline, switching channel","$1 se cayó/offline, cambiando de canal","$1 оффлайн, меняю канал","$1 已离线，正在换频道","$1 ist offline, Kanal wird gewechselt","$1 hors ligne, changement de chaîne","$1 çevrimdışı, kanal değiştiriliyor","$1 がオフライン、チャンネルを切り替えます"]),
 (r"^(.+) (?:ficou offline|mudou para «.+»); trocando de canal$", ["$1 left the game or went offline; switching channel","$1 salió del juego o quedó offline; cambiando de canal","$1 сменил игру или оффлайн; меняю канал","$1 离开了游戏或已离线；正在换频道","$1 hat das Spiel verlassen oder ist offline; Kanalwechsel","$1 a quitté le jeu ou est hors ligne ; changement de chaîne","$1 oyundan çıktı veya çevrimdışı; kanal değişiyor","$1 がゲームを離れたかオフライン；チャンネルを切り替えます"]),
 (r"^Pausado · (\d+) min$", ["Paused · $1 min","En pausa · $1 min","Пауза · $1 мин","已暂停 · $1 分钟","Pausiert · $1 Min.","En pause · $1 min","Duraklatıldı · $1 dk","一時停止 · $1分"]),
]
data = {"langs": {}}
for i, l in enumerate(LANGS):
    data["langs"][l] = {"exact": exact[l], "patterns": [[rx, tpl[i]] for rx, tpl in P]}
out = root / "tosco_drops" / "static" / "i18n.json"
out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf8")
print("ok", out.name, len(exact["en"]), "frases +", len(P), "padrões ×", len(LANGS), "idiomas")
