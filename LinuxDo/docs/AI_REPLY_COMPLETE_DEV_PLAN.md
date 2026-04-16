# Linux.do AI 鑷姩鍥炲鍔熻兘 鈥?瀹屾暣寮€鍙戜换鍔¤鍒?

鏈鍒掑寘鍚?AI 鑷姩鍥炲鍔熻兘鐨勫畬鏁村疄鐜帮紝鍒嗕负涓や釜闃舵:
- **闃舵 1**: 鏁版嵁閲囬泦灞備紭鍖?(T1-T13) - 鏀寔澶氭簮鐩戞帶銆佽疆璇㈤厤缃?
- **闃舵 2**: AI 鍥炲鏍稿績鍔熻兘 (T14-T34) - 璇嗗埆銆佺敓鎴愩€佸彂甯冨洖澶?

鍚勪换鍔″師瀛愩€佸彲鍥炴粴銆佹棤鏃ユ湡渚濊禆锛岄潰鍚戞渶灏忓彲鐢ㄥ疄鐜帮紙MVP锛夛紝骞朵繚鎸佸鐜版湁娴佺▼闆朵镜鍏ュ吋瀹广€?

---

## 椤圭洰鏋舵瀯姒傝

```
鈹屸攢鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹?
鈹? 闃舵 1: 鏁版嵁閲囬泦灞?(T1-T13)                鈹?
鈹? - 澶氭簮鐩戞帶 (tag/category/latest)           鈹?
鈹? - 鏁版嵁鑱氬悎涓庡幓閲?                          鈹?
鈹? - 杞棰戠巼鎺у埗                             鈹?
鈹? - 杈撳嚭 6 鍏冪粍: (id, url, title,            鈹?
鈹?                 author_id, created_at,     鈹?
鈹?                 site)                      鈹?
鈹斺攢鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹攢鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹?
             鈹?posts 鏁版嵁搴?
             鈹?(鍚?site="linuxdo" 瀛楁)
             鈫?
鈹屸攢鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹?
鈹? 闃舵 2: AI 鍥炲灞?(T14-T34)                鈹?
鈹? - 鎶藉甯栧瓙璇嗗埆                             鈹?
鈹? - 鍐呭楠岃瘉 (閽撻奔妫€娴?                       鈹?
鈹? - AI 鍥炲鐢熸垚 (椋庢牸妯′豢) - 涓茶鎵ц        鈹?
鈹? - 鍥炲鍙戝竷鍒拌鍧?- 涓茶鎵ц                鈹?
鈹斺攢鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹?
```

---

## 闃舵渚濊禆鍏崇郴

- **T1-T13 (鏁版嵁閲囬泦)** 鏄?**T14-T34 (AI 鍥炲)** 鐨勫墠缃緷璧?
- T1-T13 涓烘暣涓郴缁熸彁渚涘笘瀛愭暟鎹簮
- T14-T34 娑堣垂甯栧瓙鏁版嵁锛屾墽琛?AI 鍥炲閫昏緫
- 涓ら樁娈靛彲浠ョ嫭绔嬫祴璇曪紝浣?T14-T34 闇€瑕?T1-T13 鎻愪緵鐨勬暟鎹粨鏋?

---

## 寮€鍙戠害瀹?

### 闃舵 1 绾﹀畾

**杈撳嚭鏁版嵁缁撴瀯 (6 鍏冪粍)**:
- **缁熶竴鏍煎紡**: `(id, url, title, author_id, created_at, site)`
  - `id`: topic_id (int) - 甯栧瓙鍞竴鏍囪瘑
  - `url`: 瀹屾暣甯栧瓙 URL (str) - 鍙洿鎺ヨ闂殑閾炬帴
  - `title`: 甯栧瓙鏍囬 (str) - 缁忚繃 HTML 瑙ｇ爜
  - `author_id`: 浣滆€呯敤鎴?ID (int, HTML 鍥為€€鏃跺彲鑳戒负 None)
  - `created_at`: 鍒涘缓鏃堕棿 ISO8601 鏍煎紡 (str, HTML 鍥為€€鏃跺彲鑳戒负 None)
  - `site`: 绔欑偣鏍囪瘑 (str) - 鍥哄畾涓?"linuxdo"
- **閲嶈璇存槑**: 鍚勬簮蹇呴』鍦ㄨ仛鍚堝墠褰掍竴鍖栦负姝?6 鍏冪粍缁撴瀯锛屼繚鎸佷笌鐜版湁 `LinuxDoSite.get_latest_posts()` 鐩稿悓鐨勬暟鎹粨鏋?
- **HTML 鍥為€€**: 褰?JSON API 涓嶅彲鐢ㄦ椂锛孒TML 瑙ｆ瀽鍙兘瀵艰嚧 `author_id` 鍜?`created_at` 涓?None锛屼笅娓稿鐞嗛渶鏀寔杩欎簺瀛楁鐨?None 鍊?

**鍏朵粬绾﹀畾**:
- 鏈厤缃?`LINUXDO_MONITOR_SOURCES` 鏃讹紝琛屼负涓庡綋鍓嶇増鏈竴鑷达紙浠?`/latest.json`锛?
- 鍗曞厓娴嬭瘯浣跨敤 `pytest`锛涚綉缁滅浉鍏虫祴璇曚竴寰?mock `LinuxDoAPIClient._make_request`
- 鏂板鏂囦欢浣跨敤涓嬪垪鍛藉悕锛?
  - `linuxdo/source_aggregator.py`
  - `linuxdo/monitor_state.py`

### 闃舵 2 绾﹀畾
- 鎵€鏈?AI 鍥炲閰嶇疆浣跨敤 `AI_REPLY_*` 鍓嶇紑
- AI 鍔熻兘鍙€氳繃 `AI_REPLY_ENABLED` 寮€鍏虫帶鍒?
- 鍥炲鐢熸垚蹇呴』閫氳繃鍐呭楠岃瘉鍜岄挀楸兼娴?
- 鍗曞厓娴嬭瘯 mock Google Gemini API 璋冪敤
- 鏂板鏂囦欢浣跨敤涓嬪垪鍛藉悕锛?
  - `linuxdo/lottery_detector.py`
  - `linuxdo/topic_content_fetcher.py`
  - `linuxdo/ai_reply_generator.py`
  - `linuxdo/reply_publisher.py`
  - `linuxdo/ai_reply_manager.py`
  - `linuxdo/ai_reply_errors.py`

---

# 闃舵 1: 鏁版嵁閲囬泦灞備紭鍖?(T1-T13)

## 鐩爣涓庤寖鍥?

- **鐩爣**
  - 鏀寔澶氭簮鐩戞帶锛氭爣绛俱€佸垎绫汇€乴atest.json锛涚粺涓€鑱氬悎鍘婚噸鍚庤緭鍑?
  - 鍙厤缃洃鎺ч鐜囷細鍏ㄥ眬涓庢寜婧愯鐩栵紱涓?鍥炲闂撮殧"瑙ｈ€?
  - 瀹屽叏鍏煎鐜版湁涓嬫父锛氳緭鍑烘暟鎹粨鏋勪笉鍙橈紝鏈厤缃嵆鍥為€€鏃ц涓?

- **闈炵洰鏍囷紙鏈疆涓嶅仛锛?*
  - 灏嗚疆璇㈢姸鎬佽縼绉诲叆 SQLite
  - 缁嗙矑搴?Prometheus 鎸囨爣

---

## T1 閰嶇疆璇诲彇锛氭柊澧炲婧愪笌鎸夋簮棰戠巼

**鐩爣**: 浠庣幆澧冨彉閲忚鍙栧苟鏆撮湶閰嶇疆鍘熷鍊硷紝淇濇寔鏈厤缃椂琛屼负涓嶅彉

**鍙樻洿鏂囦欢**: `linuxdo/config.py`

**姝ラ**:
- 鍦?`Config` 澧炲姞鍙灞炴€э細
  - `monitor_sources_raw: Optional[str]`
  - `source_intervals_raw: Optional[str]`
  - `linuxdo_scrape_interval_minutes: Optional[int]`
  - `linuxdo_max_new_items_per_run: int` (榛樿鍊?50)
- 鍦?`Config.from_env()` 璇诲彇锛?
  - `LINUXDO_MONITOR_SOURCES`
  - `LINUXDO_SOURCE_INTERVALS`
  - `LINUXDO_SCRAPE_INTERVAL_MINUTES`锛堢己鐪佸洖閫€ `SCRAPE_INTERVAL_MINUTES`锛?
  - `LINUXDO_MAX_NEW_ITEMS_PER_RUN`锛堢己鐪?50锛?

**楠屾敹鏍囧噯**:
- 鏈缃笂杩板彉閲忔椂锛宍cfg` 琛屼负涓庣幇鐘朵竴鑷达紱璁剧疆鍚庡睘鎬у彲琚鍙?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.6 鐩戞帶婧愪笌杞閰嶇疆锛堢幆澧冨彉閲忥級
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.2 棰戠巼鎺у埗閰嶇疆锛堝叏灞€棰戠巼/鍥炲闂撮殧锛?

---

## T2 閰嶇疆鏍￠獙锛氭簮涓庨鐜囧悎娉曟€?

**鐩爣**: 瀵规簮鏍煎紡銆佹寜婧愰鐜囪繘琛屾牎楠屼笌鍛婅

**鍙樻洿鏂囦欢**: `linuxdo/config_validator.py`

**姝ラ**:
- 鏍￠獙 `LINUXDO_MONITOR_SOURCES`锛氬厑璁?`latest` | `tag:<slug>` | `category:<id>` | 缁濆 URL
- 鏍￠獙 `LINUXDO_SOURCE_INTERVALS`锛氶敭蹇呴』鍦ㄦ簮闆嗗悎鍐咃紱鍊间负鏁存暟涓?鈮?
- 鏍￠獙 `LINUXDO_MAX_NEW_ITEMS_PER_RUN`锛氬繀椤讳负鏁存暟涓?>0
- 妫€娴?`lastest.json` 鏂囨湰骞剁粰鍑?warning锛堜笉鑷姩鏇存锛?
- 濡?URL 鍩熶笌 `LINUXDO_BASE_URL` 涓嶄竴鑷达紝缁?warning

**楠屾敹鏍囧噯**:
- `python -m linuxdo.cli validate` 杈撳嚭瀵瑰簲閿欒/璀﹀憡锛屼笉褰卞搷鍏朵粬鏍￠獙椤?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.6 鐩戞帶婧愪笌杞閰嶇疆锛堥噰闆嗗師鍒?琛屼负绾︽潫/楠屾敹鏍囧噯锛?

---

## T3 婧愯В鏋愬櫒锛氳涔夊缓妯′笌瑙ｆ瀽

**鐩爣**: 灏嗗師濮嬮厤缃В鏋愪负缁撴瀯鍖栨簮娓呭崟涓庨鐜囨槧灏?

**鏂板鏂囦欢**: `linuxdo/source_aggregator.py`

**姝ラ**:
- 瀹氫箟 `@dataclass MonitorSource { key:str, type:str, value:str, interval_minutes:int|None }`
- 瀹炵幇锛?
  - `parse_sources(raw:str, base_url:str) -> List[MonitorSource]`
  - `parse_intervals(raw:str, sources:List[MonitorSource]) -> Dict[str,int]`
- 瑙勫垯锛氬幓閲嶏紙鍚?key 鍚堝苟锛夈€佺┖鐧?闈炴硶椤逛涪寮冨苟杩斿洖 `warnings`锛堟棩蹇楀嵆鍙級

**楠屾敹鏍囧噯**:
- 鍗曟祴瑕嗙洊锛氱┖杈撳叆銆佹贩鍚堝垎闅旂銆侀噸澶嶉」銆侀潪娉曢」涓?URL/闈?URL 娣峰悎

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.6 鐩戞帶婧愪笌杞閰嶇疆锛堢洃鎺х洰鏍?鐜鍙橀噺/閲囬泦鍘熷垯锛?

---

## T4 绔偣鍊欓€変笌鍥為€€绛栫暐

**鐩爣**: 涓烘瘡涓簮鐢熸垚 JSON 绔偣娓呭崟锛汮SON 澶辫触鑷姩鍥為€€ HTML

**鍙樻洿鏂囦欢**: `linuxdo/source_aggregator.py`

**姝ラ**:
- `build_candidate_urls(source, base_url) -> List[str]`锛?
  - latest: `base_url + '/latest.json'`
  - tag: `/tag/<slug>.json` 鈫?`/tag/<slug>/l/latest.json` 鈫?HTML `/tag/<slug>`
  - category: `/c/<id>.json` 鈫?`/c/<id>/l/latest.json` 鈫?HTML `/c/<id>`锛堝厑璁?3xx锛?
  - 缁濆 URL: 鑻ユ棤 `.json`锛屽厛璇?`<url>.json`锛屽啀鍥為€€ HTML

**楠屾敹鏍囧噯**:
- 涓夌被绀轰緥婧愯繑鍥炶嚦灏?1 涓€欓€夛紱鍥為€€椤哄簭绗﹀悎闇€姹傛枃妗?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.6 鐩戞帶婧愪笌杞閰嶇疆锛坱ag/category JSON 绔偣浼樺厛绾э級

---

## T5 婧愭姄鍙栵細缁熶竴杈撳嚭 6 鍏冪粍

**鐩爣**: 鍩轰簬鍊欓€夌鐐规姄鍙栧苟缁撴瀯鍖栬緭鍑?

**鍙樻洿鏂囦欢**: `linuxdo/source_aggregator.py`

**姝ラ**:
- `fetch_source_topics(source, client) -> List[tuple]`锛?
  - 渚濇璇锋眰 JSON 绔偣锛?00鈫掕В鏋愶紱寮傚父/闈?2xx鈫掍笅涓€鍊欓€夛級锛涘叏澶辫触鍒?HTML
  - JSON 瑙ｆ瀽锛氭娊鍙?`id/slug/title/created_at`锛沗author_id` 浠?`posters` 涓?鍘熷鍙戝笘"浼樺厛锛屽惁鍒欓涓?
  - **杩斿洖 6 鍏冪粍**: `(id, url, title, author_id, created_at, site)`
    - `id`: topic_id (int)
    - `url`: 瀹屾暣甯栧瓙 URL (str)
    - `title`: 甯栧瓙鏍囬 (str)
    - `author_id`: 浣滆€?ID (int, HTML 鍥為€€鏃跺彲鑳戒负 None)
    - `created_at`: ISO8601 鏃堕棿 (str, HTML 鍥為€€鏃跺彲鑳戒负 None)
    - `site`: 鍥哄畾涓?"linuxdo" (str)
  - 缂哄け瀛楁鐢?`None`

**楠屾敹鏍囧噯**:
- 涓夌被绀轰緥婧愬潎鑳借繑鍥?6 鍏冪粍鍒楄〃锛汮SON鈫扝TML 鍥為€€璺緞缁忚繃娴嬭瘯
- 杈撳嚭缁撴瀯涓?`LinuxDoSite.get_latest_posts()` 瀹屽叏涓€鑷?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.6 鐩戞帶婧愪笌杞閰嶇疆锛堢粺涓€缁撴瀯銆丣SON 浼樺厛/HTML 鍥為€€锛?

---

## T6 HTML 瑙ｆ瀽鎵╁睍锛氭寜 URL 鎶撳彇

**鐩爣**: 浣?HTML 鍥為€€鏀寔鎸囧畾鍒楄〃椤?URL锛堝綋鍓嶄粎棣栭〉锛?

**鍙樻洿鏂囦欢**: `linuxdo/api_scraper.py`

**姝ラ**:
- 灏?`get_topics_from_html()` 鎶借薄涓?`get_topics_from_html_url(url:str)`锛涗繚鐣欐棫鍑芥暟浣滀负棣栭〉灏佽
- 娌跨敤鐜版湁閫夋嫨鍣ㄤ笌娓呮礂閫昏緫锛屼粎鏇存崲璇锋眰 URL

**楠屾敹鏍囧噯**:
- 瀵规爣绛?鍒嗙被椤?URL 鍙繑鍥炰富棰樺垪琛紙鏍囬+URL锛屽叾浠栧瓧娈?`None`锛?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.6 鐩戞帶婧愪笌杞閰嶇疆锛圝SON 涓嶅彲鐢ㄦ椂鍥為€€ HTML锛?

---

## T7 鑱氬悎銆佸幓閲嶃€佹帓搴忎笌鎴柇

**鐩爣**: 澶氭簮缁撴灉鑱氬悎骞朵骇鍑虹ǔ瀹氬簭鍒?

**鍙樻洿鏂囦欢**: `linuxdo/source_aggregator.py`

**姝ラ**:
- `aggregate_sources(sources, client, max_items:int) -> List[tuple]`锛?
  - 鍚堝苟鍚勬簮缁撴灉锛堟瘡涓簮杩斿洖鐨勯兘鏄?6 鍏冪粍锛?
  - 鎸?`id` (绗竴涓厓绱? 鍘婚噸锛涙棤 id 鍒欑敤 URL 姝ｅ垯 `/t/(?:[^/]+/)?(\d+)` 鍥炲～
  - 鎺掑簭锛歚created_at` (绗簲涓厓绱? 闄嶅簭锛涚己澶辨寜鎶撳彇鏃堕棿闄嶅簭
  - 鏈€鍚庡簲鐢?`max_items` 鎴柇
  - **杩斿洖 6 鍏冪粍鍒楄〃**: `List[Tuple[int, str, str, Optional[int], Optional[str], str]]`

**楠屾敹鏍囧噯**:
- 閲嶅涓婚浠呭嚭鐜颁竴娆★紙鎸?`id` 瀛楁鍘婚噸锛?
- 鎺掑簭涓庢埅鏂鍚堥鏈?
- 杈撳嚭 6 鍏冪粍鏍煎紡涓庣害瀹氫竴鑷?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.6 鐩戞帶婧愪笌杞閰嶇疆锛堝幓閲嶄笌鎺掑簭銆丮AX_NEW_ITEMS_PER_RUN锛?

---

## T8 涓庣幇鏈夋姄鍙栨祦绋嬪鎺ワ紙淇濇寔鍏煎锛?

**鐩爣**: 寮曞叆鑱氬悎浣嗕笉鐮村潖鏃ц涓?

**鍙樻洿鏂囦欢**: `linuxdo/scraper.py`锛堟帹鑽愶級鎴?`linuxdo/api_scraper.py`

**姝ラ**:
- 鍦?`scrape_home_titles()`锛?
  - 鑻ユ棤 `LINUXDO_MONITOR_SOURCES` 鈫?缁х画璧版棫璺緞锛堝綋鍓嶅鎵樺埌 `api_scraper`锛?
  - 鍚﹀垯锛氭瀯閫?`LinuxDoAPIClient`锛岃皟鐢?`aggregate_sources(...)` 骞惰繑鍥炵粺涓€ 6 鍏冪粍
  - **纭繚杩斿洖鏍煎紡**: `List[Tuple[int, str, str, Optional[int], Optional[str], str]]`
    - 鏍煎紡: `(id, url, title, author_id, created_at, site)`

**楠屾敹鏍囧噯**:
- 鏈厤缃柊鍙橀噺鏃讹紝杈撳嚭涓庣幇鐘跺畬鍏ㄤ竴鑷达紙浠?`/latest.json`锛?
- 閰嶇疆鏂板彉閲忓悗锛岃緭鍑?6 鍏冪粍鏍煎紡涓?`LinuxDoSite.get_latest_posts()` 涓€鑷?
- 涓嬫父浠ｇ爜鏃犻渶淇敼鍗冲彲浣跨敤鏂版暟鎹粨鏋?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.6 鐩戞帶婧愪笌杞閰嶇疆锛堟湭閰嶇疆鍗冲洖閫€ /latest.json锛?

---

## T9 杞棰戠巼鎺у埗涓庣姸鎬佹寔涔呭寲

**鐩爣**: 鎸夋簮棰戠巼闂ㄦ帶鎵ц锛岃褰曟渶鍚庢墽琛屾椂闂?

**鏂板鏂囦欢**: `linuxdo/monitor_state.py`

**姝ラ**:
- **瀹氫箟鐘舵€佸瓨鍌ㄦ娊璞″眰**:
  ```python
  class MonitorStateBackend(ABC):
      @abstractmethod
      def read_state(self) -> Dict[str, Any]:
          """璇诲彇鐩戞帶鐘舵€?""
          pass

      @abstractmethod
      def write_state(self, state: Dict[str, Any]) -> None:
          """鍐欏叆鐩戞帶鐘舵€?""
          pass
  ```
- **瀹炵幇 JSON 鏂囦欢瀛樺偍锛堥粯璁わ級**:
  ```python
  class JsonStateBackend(MonitorStateBackend):
      def __init__(self, state_path: str):
          self.state_path = state_path

      def read_state(self) -> Dict[str, Any]:
          # JSON 鏂囦欢璇诲彇

      def write_state(self, state: Dict[str, Any]) -> None:
          # JSON 鍘熷瓙鍐欙紙涓存椂鏂囦欢+rename锛?
  ```
- **瀹炵幇宸ュ叿鍑芥暟**:
  - `get_state_path(lock_file_path) -> str`锛堜笌 `LOCK_FILE_PATH` 鍚岀洰褰曪級
  - `get_state_backend(backend_type: str = 'json') -> MonitorStateBackend`锛堝伐鍘傚嚱鏁帮級
  - `should_run(source, now, intervals, global_interval, fallback_interval) -> bool`锛?
    - 浼樺厛绾э細鎸夋簮 > `LINUXDO_SCRAPE_INTERVAL_MINUTES` > `SCRAPE_INTERVAL_MINUTES`
- 鍦?`aggregate_sources` 鍐呮洿鏂版墽琛岃繃鐨勬簮 `last_run_at`
- **鏂囨。璇存槑鏈潵鎵╁睍**:
  - SQLite 瀹炵幇锛歚SqliteStateBackend` 鍏变韩鐘舵€侊紙澶氬疄渚嬮儴缃诧級
  - Redis 瀹炵幇锛歚RedisStateBackend` 鍒嗗竷寮忕姸鎬?

**楠屾敹鏍囧噯**:
- 杩炵画杩愯鏃讹紝鏈埌杈鹃鐜囩獥鍙ｇ殑婧愯璺宠繃锛涚獥鍙ｅ埌杈捐嚜鍔ㄦ仮澶?
- 鎶借薄灞傝璁℃竻鏅帮紝鏈潵鍙交鏉惧垏鎹㈠埌 SQLite/Redis
- 榛樿浣跨敤 JSON 鏂囦欢瀛樺偍锛堝崟瀹炰緥閮ㄧ讲锛?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.6 鐩戞帶婧愪笌杞閰嶇疆锛堟寜婧愪笌鍏ㄥ眬棰戠巼浼樺厛绾э級

---

## T10 缁撴瀯鍖栨棩蹇椾笌缁熻

**鐩爣**: 鎻愪緵鍙娴嬫€э紝渚夸簬鎺掗殰涓庝唬鐞嗚嚜璇婃柇

**鍙樻洿鏂囦欢**: `linuxdo/source_aggregator.py`, `linuxdo/cli.py`

**姝ラ**:
- 姣忔簮鏃ュ織锛氭姄鍙栨柟寮忥紙json/html锛夈€佽繑鍥炴暟銆佽烦杩囷紙棰戠巼锛夊師鍥犮€丠TTP 鐮?寮傚父鎽樿
- 鑱氬悎鏃ュ織锛氭€婚噺銆佸幓閲嶉噺銆佹埅鏂噺涓庢渶缁堝叆搴撴暟锛堝叆搴撴棩蹇楀凡鏈夊彲寮曠敤锛?

**楠屾敹鏍囧噯**:
- 鍗曟杩愯鏃ュ織鍙竻鏅拌繕鍘熷喅绛栬矾寰勶紱閿欒鍙畾浣嶅埌鍏蜂綋婧愪笌绔偣

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.10 FR-10.7 璁板綍璇︾粏鏃ュ織涓庣粺璁?

---

## T11 鍗曞厓娴嬭瘯锛氳В鏋愩€佺鐐逛笌棰戞帶

**鐩爣**: 瑕嗙洊鍏抽敭绾嚱鏁颁笌涓昏鍒嗘敮

**鏂板鏂囦欢**:
- `tests/test_source_aggregator.py`
- `tests/test_source_fetchers.py`
- `tests/test_monitor_state.py`

**鑼冨洿**:
- `parse_sources/parse_intervals` 姝ｅ父/寮傚父/杈圭晫
- 鍊欓€夌鐐归『搴忎笌 JSON鈫扝TML 鍥為€€锛坢ock `_make_request`锛?
- `should_run` 浼樺厛绾т笌绐楀彛鍒ゅ畾

**楠屾敹鏍囧噯**:
- 鏂板娴嬭瘯鍏ㄩ儴閫氳繃锛屼笉鐮村潖鐜版湁娴嬭瘯濂椾欢

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.6 鐩戞帶婧愪笌杞閰嶇疆锛堥獙鏀朵笌杈圭晫锛?

---

## T12 闆嗘垚娴嬭瘯锛氳仛鍚堜笌鍏煎

**鐩爣**: 楠岃瘉鑱氬悎缁撴灉鍙棤缂濊繘鍏ョ幇鏈?pipeline

**鏂板鏂囦欢**: `tests/test_aggregation_integration.py`

**鑼冨洿**:
- 涓や釜婧愯繑鍥炵浉鍚?`topic_id` 鈫?鍘婚噸銆佹帓搴忎笌 `MAX_NEW_ITEMS_PER_RUN` 鎴柇
- 鏈缃?`LINUXDO_MONITOR_SOURCES` 鈫?鍥為€€鏃ц矾寰?

**楠屾敹鏍囧噯**:
- 鏂█鑱氬悎缁撴灉鏁版嵁缁撴瀯涓庢棫绠￠亾涓€鑷达紝`linuxdo/cli.py` 鍙甯稿叆搴?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.6 鐩戞帶婧愪笌杞閰嶇疆锛堝婧愯仛鍚堛€佸幓閲嶃€佸吋瀹规€э級

---

## T13 鏂囨。涓庣ず渚嬮厤缃?

**鐩爣**: 鎻愪緵鍙鍒剁殑閰嶇疆鏍蜂緥涓庡彉鏇磋鏄?

**鍙樻洿鏂囦欢**: `.env.example`, `docs/guides/USAGE_EXAMPLES.md`, `CHANGELOG.md`锛堝鏃犲垯鏂板锛?

**姝ラ**:
- `.env.example` 鏂板涓夊绀轰緥锛?
  - 浠?latest
  - latest + tag
  - latest + tag + category锛堝惈 `LINUXDO_SOURCE_INTERVALS` 绀轰緥锛?
- CHANGELOG 璇存槑鐗规€у紑鍏筹細鏈 `LINUXDO_MONITOR_SOURCES` 鍗冲洖閫€鏃ц涓?

**楠屾敹鏍囧噯**:
- 澶嶅埗绀轰緥鍒版湰鍦?`.env`锛堝凡鍏峰 Cookie 涓?API Key 鍓嶆彁锛夊嵆鍙繍琛?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?3.6 鐩戞帶婧愪笌杞閰嶇疆锛堢幆澧冨彉閲忕ず渚嬩笌璇存槑锛?

---

# 闃舵 2: AI 鍥炲鏍稿績鍔熻兘 (T14-T34)

## 鐩爣涓庤寖鍥?

- **鐩爣**
  - 鑷姩璇嗗埆鎶藉/璧犻€佺被甯栧瓙
  - 楠岃瘉鍐呭鐪熷疄鎬э紝妫€娴嬮挀楸艰创
  - 鍒嗘瀽鐜版湁鍥炲椋庢牸锛岀敓鎴愯嚜鐒剁殑鍥炲鍐呭
  - 鑷姩鍙戝竷鍥炲鍒拌鍧?
  - 璺熻釜鍥炲鐘舵€佸拰缁熻淇℃伅

- **闈炵洰鏍囷紙鏈疆涓嶅仛锛?*
  - 澶氭ā鍨嬫敮鎸侊紙浠呮敮鎸?Google Gemini锛?
  - 鍥炲鍐呭鐨勪汉宸ュ鏍告祦绋?
  - 鍥炲鏁堟灉鐨?A/B 娴嬭瘯

---

## 2.1 鎶藉璇嗗埆涓庡唴瀹硅幏鍙?(T14-T16)

### T14 鎶藉甯栧瓙璇嗗埆鍣ㄥ疄鐜?

**鐩爣**: 瀹炵幇鍩轰簬鍏抽敭璇嶇殑鎶藉甯栬瘑鍒?

**鏂板鏂囦欢**: `linuxdo/lottery_detector.py`

**姝ラ**:
- 瀹炵幇 `LotteryPostDetector` 绫?
- 浠庨厤缃鍙栧叧閿瘝鍒楄〃 `AI_REPLY_KEYWORDS`
- 瀹炵幇 `is_lottery_post(title: str) -> bool` 鏂规硶
- 鍏抽敭璇嶅尮閰嶄笉鍖哄垎澶у皬鍐?
- 瀹炵幇 `get_lottery_keywords() -> List[str]` 鏂规硶锛堢敤浜庤皟璇曪級

**楠屾敹鏍囧噯**:
- 鑳借瘑鍒寘鍚厤缃叧閿瘝鐨勬爣棰?
- 鑳芥帓闄や笉鍖呭惈鍏抽敭璇嶇殑鏍囬
- 鍏抽敭璇嶅尮閰嶄笉鍙楀ぇ灏忓啓褰卞搷
- 鍗曞厓娴嬭瘯瑕嗙洊姝ｅ父/杈圭晫鎯呭喌

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.1 鎶藉甯栧瓙璇嗗埆锛團R-1.1 鑷?FR-1.4锛?

---

### T15 鍐呭鑾峰彇鍔熻兘瀹炵幇

**鐩爣**: 浠?API 鑾峰彇瀹屾暣甯栧瓙鍐呭鍜屽洖澶?

**鏂板鏂囦欢**: `linuxdo/topic_content_fetcher.py`

**姝ラ**:
- 瀹炵幇 `TopicContentFetcher` 绫?
- 灏佽 `LinuxDoAPIClient` 璋冪敤
- 瀹炵幇 `fetch_topic_content(topic_id: int) -> Optional[TopicContent]`
- 瑙ｆ瀽 topic JSON 鏁版嵁锛氭爣棰樸€佹鏂囥€佸洖澶嶅垪琛?
- 瑙ｆ瀽鍥炲鐨勭敤鎴蜂俊鎭細username, user_id, content, created_at
- 瀹炵幇鐢ㄦ埛杩囨护锛歚should_skip_author(user_id: Optional[int], username: Optional[str]) -> bool`
  - 鏀寔鎸?user_id 杩囨护锛氭鏌ユ槸鍚﹀湪 `AI_REPLY_SKIP_USER_ID_MIN` 鑷?`AI_REPLY_SKIP_USER_ID_MAX` 鑼冨洿鍐?
  - 鏀寔鎸?username 杩囨护锛氳В鏋?`AI_REPLY_SKIP_USERS`锛堥€楀彿鍒嗛殧锛?
    - 绾暟瀛楅」浣滀负 user_id 鍖归厤
    - 瀛楃涓查」浣滀负 username 鍖归厤
- 瀹炵幇鍥炲鏁伴噺妫€鏌ワ細`has_enough_replies(reply_count: int) -> bool`

**楠屾敹鏍囧噯**:
- 鎴愬姛鑾峰彇甯栧瓙鏍囬銆佹鏂囥€佸洖澶?
- 姝ｇ‘瑙ｆ瀽鐢ㄦ埛淇℃伅
- 杩囨护鎸囧畾 user_id 鑼冨洿锛坄AI_REPLY_SKIP_USER_ID_MIN` 鑷?`AI_REPLY_SKIP_USER_ID_MAX`锛?
- 姝ｇ‘杩囨护 `AI_REPLY_SKIP_USERS` 涓殑鐢ㄦ埛锛堟敮鎸?ID 鍜岀敤鎴峰悕锛?
- 澶勭悊 API 閿欒骞惰繑鍥炴槑纭殑閿欒淇℃伅

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.2 鍐呭鑾峰彇锛團R-2.1 鑷?FR-2.5锛?

---

### T16 鍐呭楠岃瘉鍔熻兘瀹炵幇

**鐩爣**: 浣跨敤 AI 楠岃瘉甯栧瓙鐪熷疄鎬у拰妫€娴嬮挀楸?

**鍙樻洿鏂囦欢**: `linuxdo/ai_reply_generator.py`

**姝ラ**:
- 瀹炵幇 `validate_content(topic_content: TopicContent) -> ContentValidation` 鏂规硶
- 瀹氫箟 `@dataclass ContentValidation { is_lottery_related: bool, is_phishing: bool, reason: str }`
- 鏋勫缓楠岃瘉 prompt锛堝寘鍚?7 绉嶉挀楸肩壒寰侊級锛?
  - 瑕佹眰绉佷俊鎴栨坊鍔犲閮ㄨ仈绯绘柟寮?
  - 绱㈣鏁忔劅淇℃伅
  - 鍖呭惈鍙枒澶栭儴閾炬帴
  - 鎵胯涓嶅垏瀹為檯鐨勫洖鎶?
  - 瑕佹眰浠樿垂/杞处
  - 浣跨敤绱ц揩鎬ц瑷€
  - 瑕佹眰杞彂鎴栨媺浜哄ご
- 璋冪敤 Gemini API锛岃姹傝繑鍥?JSON 鏍煎紡
- 瑙ｆ瀽 JSON 鍝嶅簲锛岃繑鍥?ContentValidation 瀵硅薄

**楠屾敹鏍囧噯**:
- 姝ｇ‘璇嗗埆鐪熷疄鎶藉甯?
- 妫€娴嬪父瑙侀挀楸肩壒寰侊紙7 绉嶏級
- 杩斿洖娓呮櫚鐨勫垽鏂悊鐢?
- 澶勭悊 JSON 瑙ｆ瀽閿欒

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.3 鍐呭楠岃瘉锛團R-3.1 鑷?FR-3.3锛?

---

## 2.2 椋庢牸鍒嗘瀽涓庡洖澶嶇敓鎴?(T17-T21)

### T17 鍥炲瑕佹眰鎻愬彇瀹炵幇

**鐩爣**: 浠庡笘瀛愭鏂囦腑鎻愬彇妤间富鐨勫洖澶嶈姹?

**鍙樻洿鏂囦欢**: `linuxdo/ai_reply_generator.py`

**姝ラ**:
- 瀹炵幇 `extract_reply_requirements(content: str) -> ReplyRequirements` 鏂规硶
- 瀹氫箟 `@dataclass ReplyRequirements { has_requirements: bool, requirements_text: str, key_points: List[str] }`
- 鏋勫缓瑕佹眰鎻愬彇 prompt
- 璋冪敤 Gemini API锛岃姹傝繑鍥?JSON 鏍煎紡
- 瑙ｆ瀽瑕佹眰鍜屽叧閿偣鍒楄〃

**楠屾敹鏍囧噯**:
- 璇嗗埆鏄庣‘鐨勫洖澶嶈姹?
- 鎻愬彇鍏抽敭瑕佺偣鍒楄〃
- 鏃犺姹傛椂杩斿洖绌虹粨鏋?
- 澶勭悊鍚勭琛ㄨ揪鏂瑰紡鐨勮姹?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.4 鍥炲瑕佹眰鎻愬彇锛團R-4.1 鑷?FR-4.4锛?

---

### T18 鍥炲椋庢牸鍒嗘瀽瀹炵幇

**鐩爣**: 娣卞害鍒嗘瀽鐜版湁鍥炲鐨勯鏍肩壒寰?

**鍙樻洿鏂囦欢**: `linuxdo/ai_reply_generator.py`

**姝ラ**:
- 瀹炵幇 `_analyze_reply_style(replies: List[Reply]) -> ReplyStyleAnalysis` 鏂规硶
- 瀹氫箟 `@dataclass ReplyStyleAnalysis { avg_length, median_length, common_patterns, tone, has_emojis, has_mentions, language_style }`
- 璁＄畻闀垮害缁熻锛堝钩鍧囧€笺€佷腑浣嶆暟锛?
- 妫€娴嬭〃鎯呯鍙蜂娇鐢紙Unicode emoji + 鏂囨湰琛ㄦ儏锛?
- 璇嗗埆 9 绉嶅父瑙佽〃杈炬ā寮忥細
  - 鎰熻阿琛ㄨ揪锛堟劅璋璋㈣阿锛?
  - 鏀寔琛ㄨ揪锛堟敮鎸亅璧瀨椤讹級
  - 鍙備笌琛ㄨ揪锛堝弬涓巪鍙傚姞锛?
  - 姝ｉ潰璇勪环锛堜笉閿檤濂絴妫掞級
  - 鎶藉鐩稿叧锛堣繍姘攟涓锛?
  - 绉板懠妤间富锛堟ゼ涓粅LZ锛?
  - 鎰熷徆鍙蜂娇鐢?
  - 鐪佺暐鍙蜂娇鐢?
  - 绗戝０琛ㄨ揪锛堝搱鍝坾鍛靛懙锛?
- 鍒ゆ柇璇皵锛坈asual/formal/enthusiastic锛?
- 鍒嗘瀽璇█椋庢牸锛坈hinese/mixed锛?

**楠屾敹鏍囧噯**:
- 鍑嗙‘璁＄畻闀垮害缁熻
- 璇嗗埆鎵€鏈?9 绉嶈〃杈炬ā寮?
- 鍚堢悊鍒ゆ柇璇皵
- 姝ｇ‘鍒嗘瀽璇█椋庢牸

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.5 鍥炲椋庢牸鍒嗘瀽锛團R-5.1 鑷?FR-5.6锛?

---

### T19 AI 鍥炲鐢熸垚瀹炵幇

**鐩爣**: 鐢熸垚鑷劧銆佺鍚堥鏍肩殑鍥炲鍐呭

**鍙樻洿鏂囦欢**: `linuxdo/ai_reply_generator.py`

**姝ラ**:
- 瀹炵幇 `generate_reply(topic_content: TopicContent, requirements: Optional[ReplyRequirements]) -> Optional[str]` 鏂规硶
- 璋冪敤 `_analyze_reply_style()` 鍒嗘瀽椋庢牸
- 鏋勫缓娣卞害妯′豢 prompt锛?
  - 瑙掕壊璁惧畾锛氱湡瀹炶鍧涚敤鎴?
  - 甯栧瓙淇℃伅锛氭爣棰樸€佹鏂囥€佸洖澶嶈姹?
  - 鍥炲绀轰緥锛氬叾浠栫敤鎴风殑鐪熷疄鍥炲
  - 椋庢牸鍒嗘瀽锛氳缁嗙殑椋庢牸鐗瑰緛
  - 妯′豢瑕佹眰锛? 涓繁搴︽ā浠挎寚浠?
  - 绾︽潫鏉′欢锛氶暱搴︺€佸唴瀹广€佹牸寮?
- 閰嶇疆 Gemini 鐢熸垚鍙傛暟锛?
  - `temperature`: 鎺у埗闅忔満鎬?(0.0-1.0)
  - `max_output_tokens`: 鏈€澶ц緭鍑?token 鏁帮紙娉ㄦ剰锛欸emini 浣跨敤 max_output_tokens锛屼笉鏄?max_tokens锛?
  - `top_p`: 鏍搁噰鏍峰弬鏁?(0.0-1.0)
  - `top_k`: Top-K 閲囨牱鍙傛暟
- 瀹炵幇瓒呮椂澶勭悊锛?0 绉掞級
- 娓呯悊 markdown 鏍煎紡

**楠屾敹鏍囧噯**:
- 鐢熸垚鍐呭闀垮害鍚堢悊锛?-150 瀛楃锛?
- 椋庢牸鑷劧锛屼笉鏆撮湶 AI 鐗瑰緛
- 閬靛畧鍥炲瑕佹眰锛堝鏈夛級
- 姝ｇ‘澶勭悊瓒呮椂鍜岄敊璇?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.6 AI 鍥炲鐢熸垚锛團R-6.1 鑷?FR-6.6锛?

---

### T20 鍥炲鍐呭楠岃瘉瀹炵幇

**鐩爣**: 楠岃瘉鍜岃繃婊ょ敓鎴愮殑鍥炲鍐呭

**鍙樻洿鏂囦欢**: `linuxdo/ai_reply_generator.py`

**姝ラ**:
- 瀹炵幇 `_validate_and_filter_reply(reply_content: str, topic_id: Optional[int]) -> Optional[str]` 鏂规硶
- 妫€鏌ユ渶灏忛暱搴︼紙5 瀛楃锛?
- 闄愬埗鏈€澶ч暱搴﹀苟鏅鸿兘鎴柇锛堜繚鎸佽涔夊畬鏁达級
- 杩囨护 7 绉嶇姝㈡ā寮忥細
  - 鎴戞槸.*AI
  - 浣滀负.*AI
  - 浜哄伐鏅鸿兘
  - 鏈哄櫒浜?
  - 鑷姩鍥炲
  - Generated by
  - AI generated
- 輸出净化：移除 <script> 与内联事件属性（如 onclick）、移除非白名单域名链接、裸露 URL 与 Markdown 链接（默认不允许外链）；记录被剥离项计数到日志。
- 妫€娴嬭繃浜庣畝鍗曠殑鍥炲锛堝崟瀛楄瘝锛?
- 楠岃瘉鎶藉鐩稿叧鎬э紙蹇呴』鍖呭惈鐩稿叧鍏抽敭璇嶏級

**楠屾敹鏍囧噯**:
- 鎷掔粷杩囩煭鎴栬繃闀垮洖澶?
- 鎴愬姛杩囨护鎵€鏈夌姝㈡ā寮?
- 鎷掔粷杩囦簬绠€鍗曟垨涓嶇浉鍏崇殑鍥炲
- 鎴柇鏃朵繚鎸佽涔夊畬鏁?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.7 鍥炲鍐呭楠岃瘉锛團R-7.1 鑷?FR-7.6锛?

---

### T21 Gemini API 闆嗘垚涓庨敊璇鐞?

**鐩爣**: 瀹屾暣鐨?AI 妯″瀷璋冪敤娴佺▼

**鍙樻洿鏂囦欢**: `linuxdo/ai_reply_generator.py`

**姝ラ**:
- 瀹炵幇 `_initialize_model()` 鏂规硶
- 浠庨厤缃鍙?`google_api_key`锛坄config.google_api_key`锛?
- 濡傛灉 `google_api_key` 涓虹┖鎴栨湭璁剧疆锛屾姏鍑?`ConfigurationError("GOOGLE_API_KEY is required for AI reply generation")`
- 浣跨敤 API Key 鍒濆鍖?Gemini 妯″瀷
- 璁剧疆瀹夊叏绾у埆锛圚armBlockThreshold锛?
- 瀹炵幇 `_generate_with_ai(prompt: str, topic_id: Optional[int]) -> Optional[str]` 鏂规硶
- 瀹炵幇瓒呮椂澶勭悊锛?0 绉掞級
- 澶勭悊鐗规畩閿欒锛?
  - API 閰嶉瓒呴檺
  - 鍐呭琚繃婊?
  - 璁よ瘉澶辫触锛圓PI Key 鏃犳晥锛?
  - 缃戠粶瓒呮椂

**楠屾敹鏍囧噯**:
- 鎴愬姛鍒濆鍖?Gemini 妯″瀷
- 缂哄皯 API Key 鏃剁珛鍗冲け璐ュ苟缁欏嚭娓呮櫚閿欒
- 姝ｇ‘澶勭悊鍚勭閿欒鎯呭喌
- 瓒呮椂淇濇姢鐢熸晥
- 鏃ュ織璁板綍瀹屾暣

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?閰嶇疆 3.3 鍐呭鎺у埗閰嶇疆

---

## 2.3 鍥炲鍙戝竷涓庨敊璇鐞?(T22-T24)

### T22 鍥炲鍙戝竷鍣ㄥ疄鐜?

**鐩爣**: 閫氳繃 Discourse API 鍙戝竷鍥炲

**鏂板鏂囦欢**: `linuxdo/reply_publisher.py`

**姝ラ**:
- 瀹炵幇 `ReplyPublisher` 绫?
- 瀹氫箟 `@dataclass PublishResult { success: bool, post_id: Optional[int], error_message: Optional[str], retry_after: Optional[int] }`
- 瀹炵幇 `publish_reply(topic_id: int, content: str) -> PublishResult` 鏂规硶
- 楠岃瘉杈撳叆鍙傛暟
- 纭繚璁よ瘉鐘舵€?
- 鑾峰彇 CSRF Token
- 鏍煎紡鍖?Discourse API 璇锋眰鏁版嵁
- 鍙戦€?POST 璇锋眰鍒?`/posts.json`
- 澶勭悊 HTTP 鍝嶅簲鐘舵€侊細
  - 200: 鎴愬姛锛屾彁鍙?post_id
  - 429: 棰戠巼闄愬埗锛屾彁鍙?retry_after
  - 403: 鏉冮檺閿欒锛屽仠姝㈤噸璇?
  - 422: 楠岃瘉閿欒锛屽仠姝㈤噸璇?
  - 鍏朵粬: 璁板綍閿欒骞堕噸璇?

**CSRF 失效重取策略**
- 触发条件（任一满足即触发）：
  - 返回 422 且响应体/错误信息包含 invalid authenticity token/CSRF 等关键词；
  - 返回 403 且响应体提示未登录/CSRF 相关错误；
  - 本地缓存的 CSRF Token 绑定的会话 Cookie 与当前请求前检测到的 Cookie 值不一致（例如重新登录）。
- 处理流程:
  - 立即调用 `_ensure_csrf_token()` 重新获取 CSRF Token（刷新缓存）；
  - 使用新 Token 仅重试本次发布一次（计入重试次数上限）；
  - 若仍失败，则不再重复刷新，返回 `auth_error/invalid_csrf` 分类错误并终止后续重试。
- 日志与可观测性:
  - 记录 `csrf_refresh_attempted: true/false`、`csrf_refreshed: true/false`、`retry_count`、`last_status_code`；
  - 刷新后重试成功时打点 `csrf_recovered: true`，便于统计恢复率。
**楠屾敹鏍囧噯**:
- 鎴愬姛鍙戝竷杩斿洖 post_id
- 姝ｇ‘澶勭悊棰戠巼闄愬埗锛?29锛?
- 璁よ瘉澶辫触绔嬪嵆鍋滄
- 楠岃瘉閿欒涓嶉噸璇?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.8 鍥炲鍙戝竷锛團R-8.1 鑷?FR-8.8锛?

---

### T23 璁よ瘉涓?CSRF Token 绠＄悊

**鐩爣**: 绠＄悊鐧诲綍鐘舵€佸拰 CSRF Token

**鍙樻洿鏂囦欢**: `linuxdo/reply_publisher.py`

**姝ラ**:
- 瀹炵幇 `_ensure_authentication() -> bool` 鏂规硶
- 妫€鏌?cookies 鏄惁鍖呭惈璁よ瘉淇℃伅
**CSRF Token 缓存与失效策略**
- 缓存内容：token、fetched_at（单调时钟）、session_cookie_hash；
- 主动失效：检测到会话 Cookie 变化（哈希不一致）时强制刷新；
- 被动失效：发布阶段若命中 T22 的触发条件，立即刷新并仅重试一次；
- 可选 TTL：默认 10 分钟（可配置），TTL 内不主动刷新；
- 并发保障：同一进程内刷新加锁，避免并发重复刷新。
- 瀹炵幇 `_publish_with_retry(reply_data: Dict) -> PublishResult` 鏂规硶
- 瀹炵幇鎸囨暟閫€閬跨瓥鐣ワ細
  - 鏈€澶ч噸璇曟鏁帮細閰嶇疆鍊硷紙榛樿 3锛?
  - 閫€閬挎椂闂达細1s, 2s, 4s, 8s, ...
  - 鏈€澶у欢杩燂細30 绉?
- 瀹氫箟涓嶉噸璇曠殑閿欒锛?
  - 403: 鏉冮檺閿欒
  - 422: 楠岃瘉閿欒
  - 璁よ瘉澶辫触
- 璁板綍姣忔閲嶈瘯灏濊瘯
- 杩斿洖鏈€缁堢粨鏋?
**楠屾敹鏍囧噯**:
- 閲嶈瘯閫昏緫姝ｇ‘鎵ц
- 鎸囨暟閫€閬挎椂闂村噯纭?
- 涓嶉噸璇曠殑鎯呭喌绔嬪嵆杩斿洖



**鏂板鏂囦欢**: `linuxdo/ai_reply_manager.py`
- 璁板綍璇︾粏鐨勮烦杩囩悊鐢?

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.9 鍥炲鏉′欢妫€鏌ワ紙FR-9.1 鑷?FR-9.4锛?

---

### T24 与 CSRF 刷新的协同

**目标**: 与 CSRF 刷新策略的调用与重试配额协调

**内容**:
- 命中 CSRF 触发条件时，优先执行一次“刷新并重试”（该重试计入最大重试次数配额）；
- 每次发布最多发生一次 CSRF 刷新，避免循环；
- 刷新失败或刷新后仍失败，不再进入指数退避循环，直接返回分类错误。

**验收标准**:
- 刷新并重试路径仅发生一次；失败路径直接分类错误且不进入指数退避。

---

### T26 AI 鍥炲绠＄悊鍣ㄥ疄鐜?

**鐩爣**: 瀹炵幇瀹屾暣鐨?AI 鍥炲宸ヤ綔娴?

**鏂板鏂囦欢**: `linuxdo/ai_reply_manager.py`

**閲嶈**: AI 鍥炲绠＄悊鍣?*浠呮秷璐规暟鎹簱鏌ヨ缁撴灉**锛屼笉鐩存帴娑堣垂鑱氬悎灞傜殑 6 鍏冪粍杈撳嚭銆?

**姝ラ**:
- 瀹炵幇 `AIReplyManager` 绫?
- 鍒濆鍖栨墍鏈夊瓙妯″潡锛?
  - LotteryPostDetector
  - TopicContentFetcher
  - AIReplyGenerator
  - ReplyPublisher
- **瀹氫箟鏁版嵁缁撴瀯** (TypedDict 鐢ㄤ簬绫诲瀷鎻愮ず):
  ```python
  # 鏁版嵁搴撴煡璇㈣繑鍥炵殑缁撴瀯锛堝尯鍒?db_id 鍜?topic_id锛?
  class AIReplyPostData(TypedDict):
      db_id: int                   # 鏁版嵁搴撹 id锛堢敤浜庢洿鏂扮姸鎬侊級
      topic_id: int                # 璁哄潧涓婚 id锛堢敤浜?API 璋冪敤锛?
      url: str                     # 瀹屾暣甯栧瓙 URL
      title: str                   # 甯栧瓙鏍囬
      author_id: Optional[int]     # 浣滆€?ID
  ```
- 瀹炵幇 `process_lottery_posts(posts: List[Tuple[int, str, str, int, Optional[int]]]) -> int` 鎵归噺澶勭悊
  - **杈撳叆**: 浠庢暟鎹簱鏌ヨ鐨?5 鍏冪粍 `(db_id, url, title, topic_id, author_id)`
    - `db_id`: 鏁版嵁搴撹 id锛坧osts 琛ㄧ殑涓婚敭锛?
    - `url`: 甯栧瓙 URL
    - `title`: 甯栧瓙鏍囬
    - `topic_id`: 璁哄潧涓婚 id
    - `author_id`: 浣滆€呯敤鎴?id (鍙兘涓?None)
  - **娉ㄦ剰**: 杩欐槸浠?`storage.fetch_posts_for_ai_reply()` 杩斿洖鐨勬牸寮忥紝涓嶆槸鑱氬悎灞傜殑 6 鍏冪粍
- 瀹炵幇 `_process_single_post(db_id: int, topic_id: int, url: str, title: str, author_id: Optional[int]) -> bool` 鍗曞笘娴佺▼锛?
  1. 浣跨敤 `db_id` 鏍囪鐘舵€佷负 pending: `storage.update_ai_reply_status(db_id, "pending")`
  2. 浣跨敤 `topic_id` 鑾峰彇甯栧瓙鍐呭: `_fetch_topic_content(topic_id)`
  3. 妫€鏌ュ洖澶嶆潯浠讹紙_should_reply_to_post锛?
  4. 鐢熸垚 AI 鍥炲锛坃generate_reply锛?
  5. 浣跨敤 `topic_id` 鍙戝竷鍥炲: `_publish_reply(topic_id, reply_content)`
  6. 浣跨敤 `db_id` 鏇存柊鐘舵€? `storage.update_ai_reply_status(db_id, "replied", reply_content)`
- **鍏抽敭鍖哄垎**:
  - `db_id` 鐢ㄤ簬鎵€鏈夋暟鎹簱鎿嶄綔锛圲PDATE posts WHERE id=?锛?
  - `topic_id` 鐢ㄤ簬鎵€鏈?API 璋冪敤锛堣幏鍙栧唴瀹广€佸彂甯冨洖澶嶏級
- 闆嗘垚鎵€鏈夐敊璇鐞?
- 璁板綍璇︾粏鏃ュ織鍜岀粺璁?

**楠屾敹鏍囧噯**:
- 鎵归噺澶勭悊澶氫釜甯栧瓙
- 鍗曞笘娴佺▼瀹屾暣鏃犺
- 姝ｇ‘浣跨敤 db_id 鏇存柊鏁版嵁搴撶姸鎬?
- 姝ｇ‘浣跨敤 topic_id 杩涜 API 璋冪敤
- 瀹屾暣鐨勫鐞嗘棩蹇?
- 绫诲瀷娉ㄨВ娓呮櫚锛孖DE 鍙互姝ｇ‘鎻愮ず瀛楁鍚箟

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.10 瀹屾暣宸ヤ綔娴佺▼锛團R-10.1 鑷?FR-10.7锛?

---

### T27 棰戠巼鎺у埗瀹炵幇

**鐩爣**: 鍥炲鏁伴噺鍜屾椂闂撮棿闅旀帶鍒?

**鍙樻洿鏂囦欢**: `linuxdo/ai_reply_manager.py`

**姝ラ**:
- 鍦?`AIReplyManager` 涓坊鍔犻鐜囨帶鍒跺睘鎬э細
  - `last_reply_time: Optional[datetime]`
  - `reply_count_this_run: int`
  - `ai_reply_max_per_run: int` (浠庨厤缃?AI_REPLY_MAX_PER_RUN 璇诲彇)
  - `reply_interval_minutes: int` (浠庨厤缃?AI_REPLY_INTERVAL_MINUTES 璇诲彇)
- 瀹炵幇 `_can_reply_now() -> bool` 鏂规硶
- 妫€鏌ヤ袱娆″洖澶嶇殑鏃堕棿闂撮殧
- 鍦?`process_lottery_posts` 涓簲鐢ㄩ鐜囨帶鍒讹細
  - 妫€鏌ユ瘡娆¤繍琛屾渶澶ф暟閲?
  - 妫€鏌ユ椂闂撮棿闅?
  - 杈惧埌闄愬埗鍚庤烦杩囧墿浣欏笘瀛?
- 姣忔鎴愬姛鍥炲鍚庢洿鏂?`last_reply_time`
- 鍥炲闂村鍔?2 绉掑欢杩?

**楠屾敹鏍囧噯**:
- 涓ユ牸閬靛畧鏁伴噺闄愬埗
- 涓ユ牸閬靛畧鏃堕棿闂撮殧
- 杈惧埌闄愬埗鍚庢纭烦杩?
- 鏃ュ織璁板綍闄愬埗鍘熷洜

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.10 瀹屾暣宸ヤ綔娴佺▼锛團R-10.4, FR-10.5锛?
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?閰嶇疆 3.2 棰戠巼鎺у埗閰嶇疆

---

## 2.5 鏁版嵁搴撲笌閰嶇疆 (T28-T29)

### T28 鏁版嵁搴撴墿灞?

**鐩爣**: 娣诲姞 AI 鍥炲鐩稿叧瀛楁

**鍙樻洿鏂囦欢**: `linuxdo/storage.py`, `migrations/00X_add_ai_reply_fields.py`

**姝ラ**:
- **杩佺Щ鑴氭湰浣跨敤瀛樺湪鎬ф鏌ワ紙閬垮厤閲嶅娣诲姞锛?*:
  ```python
  def check_column_exists(conn, table, column):
      """浣跨敤 PRAGMA table_info 妫€鏌ュ垪鏄惁瀛樺湪"""
      cur = conn.execute(f"PRAGMA table_info({table})")
      columns = [row[1] for row in cur.fetchall()]
      return column in columns

  # 浠呭湪瀛楁涓嶅瓨鍦ㄦ椂娣诲姞
  if not check_column_exists(conn, 'posts', 'ai_reply_status'):
      conn.execute("ALTER TABLE posts ADD COLUMN ai_reply_status TEXT DEFAULT NULL")

  if not check_column_exists(conn, 'posts', 'ai_reply_content'):
      conn.execute("ALTER TABLE posts ADD COLUMN ai_reply_content TEXT DEFAULT NULL")

  if not check_column_exists(conn, 'posts', 'ai_reply_at'):
      conn.execute("ALTER TABLE posts ADD COLUMN ai_reply_at DATETIME DEFAULT NULL")

  if not check_column_exists(conn, 'posts', 'ai_reply_post_id'):
      conn.execute("ALTER TABLE posts ADD COLUMN ai_reply_post_id INTEGER DEFAULT NULL")
  ```
- 鍦?`posts` 琛ㄦ坊鍔犲瓧娈碉紙濡傛灉涓嶅瓨鍦級锛?
  - `ai_reply_status TEXT DEFAULT NULL` (pending/replied/skipped/failed)
  - `ai_reply_content TEXT DEFAULT NULL`
  - `ai_reply_at DATETIME DEFAULT NULL`
  - `ai_reply_post_id INTEGER DEFAULT NULL`
- 语义说明：`ai_reply_status IS NULL` 表示新建/未处理（new）状态；为避免不必要迁移，默认采用 NULL=新 的语义；如需显式状态可将 `new` 加入枚举并相应调整查询与索引。
- 鍒涘缓绱㈠紩锛堜娇鐢?IF NOT EXISTS锛夛細
  - `CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_status ON posts(ai_reply_status)`
  - `CREATE INDEX IF NOT EXISTS idx_posts_ai_reply_at ON posts(ai_reply_at) WHERE ai_reply_at IS NOT NULL`
- 缂栧啓杩佺Щ鑴氭湰锛堟敮鎸佸悜鍓嶅拰鍥炴粴锛?
- 瀹炵幇杈呭姪鍑芥暟锛?
  - `update_ai_reply_status(post_id, status, content=None)`
  - `fetch_posts_for_ai_reply(limit=100)`

**楠屾敹鏍囧噯**:
- 瀛楁姝ｇ‘娣诲姞锛堝凡瀛樺湪鍒欒烦杩囷級
- 绱㈠紩鍒涘缓鎴愬姛锛堝凡瀛樺湪鍒欒烦杩囷級
- 閲嶅杩愯杩佺Щ鑴氭湰涓嶆姤閿?
- 杩佺Щ鍙洖婊?
- 杈呭姪鍑芥暟宸ヤ綔姝ｅ父

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?绗洓绔?鏁版嵁搴撻渶姹?

---

### T29 閰嶇疆绠＄悊瀹炵幇

**鐩爣**: 娣诲姞鎵€鏈?AI 鍥炲閰嶇疆椤?

**鍙樻洿鏂囦欢**: `linuxdo/config.py`

**姝ラ**:
- 鍦?`Config` 绫绘坊鍔?AI 鍥炲鐩稿叧閰嶇疆锛?
  - `google_api_key: str` (**GOOGLE_API_KEY**, 蹇呭～)
  - `ai_reply_enabled: bool` (AI_REPLY_ENABLED)
  - `ai_reply_keywords: str` (AI_REPLY_KEYWORDS)
  - `ai_reply_max_per_run: int` (AI_REPLY_MAX_PER_RUN)
  - `ai_reply_interval_minutes: int` (AI_REPLY_INTERVAL_MINUTES)
  - `ai_reply_min_existing_replies: int` (AI_REPLY_MIN_EXISTING_REPLIES)
  - `ai_reply_max_reply_length: int` (AI_REPLY_MAX_REPLY_LENGTH)
  - `ai_reply_sample_size: int` (AI_REPLY_SAMPLE_SIZE)
  - `ai_reply_skip_users: str` (AI_REPLY_SKIP_USERS)
  - `ai_reply_skip_user_id_min: int` (AI_REPLY_SKIP_USER_ID_MIN)
  - `ai_reply_skip_user_id_max: int` (AI_REPLY_SKIP_USER_ID_MAX)
  - `ai_model_name: str` (AI_MODEL_NAME)
  - `ai_temperature: float` (AI_TEMPERATURE, 鑼冨洿 0.0-1.0)
  - `ai_max_output_tokens: int` (AI_MAX_OUTPUT_TOKENS, 鎺ㄨ崘 150-500)
  - `ai_top_p: float` (AI_TOP_P, 鑼冨洿 0.0-1.0)
  - `ai_top_k: int` (AI_TOP_K, 鎺ㄨ崘 1-100)
- **Gemini API 鍙傛暟鏄犲皠琛?*锛?
  | 鐜鍙橀噺 | Config 灞炴€?| Gemini API 鍙傛暟 | 鑼冨洿/榛樿鍊?|
  |---------|-----------|----------------|-----------|
  | AI_TEMPERATURE | ai_temperature | temperature | 0.0-1.0 (榛樿 0.7) |
  | AI_MAX_OUTPUT_TOKENS | ai_max_output_tokens | max_output_tokens | >0 (榛樿 200) |
  | AI_TOP_P | ai_top_p | top_p | 0.0-1.0 (榛樿 0.95) |
  | AI_TOP_K | ai_top_k | top_k | >0 (榛樿 40) |
- 璁剧疆鍚堢悊鐨勯粯璁ゅ€?
- 鍦?`config_validator.py` 涓疄鐜伴厤缃牎楠岋細
  - **GOOGLE_API_KEY**: 蹇呭～锛屼笉鑳戒负绌猴紙褰?`ai_reply_enabled=True` 鏃讹級
  - temperature: 0 鈮?value 鈮?1
  - max_output_tokens: value > 0 涓?value 鈮?2048
  - top_p: 0 鈮?value 鈮?1
  - top_k: value > 0
- 濡傛灉 `ai_reply_enabled=True` 浣?`google_api_key` 涓虹┖锛屾姏鍑?`ConfigurationError("GOOGLE_API_KEY is required when AI_REPLY_ENABLED=true")`

**楠屾敹鏍囧噯**:
- 鎵€鏈夐厤缃彲璇诲彇
- 榛樿鍊煎悎鐞?
- **GOOGLE_API_KEY 缂哄け鏃剁粰鍑烘竻鏅伴敊璇?*
- 楠岃瘉閿欒娓呮櫚
- 绫诲瀷杞崲姝ｇ‘

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?绗笁绔?閰嶇疆闇€姹傦紙3.1-3.4锛?

---

## 2.6 娴嬭瘯 (T30-T34)

### T30 鍗曞厓娴嬭瘯 - 鎶藉璇嗗埆涓庡唴瀹硅幏鍙?

**鏂板鏂囦欢**:
- `tests/test_lottery_detector.py`
- `tests/test_topic_content_fetcher.py`

**瑕嗙洊鑼冨洿**:
- **鎶藉璇嗗埆鍣?*:
  - 娴嬭瘯姝ｇ‘璇嗗埆鍖呭惈鍏抽敭璇嶇殑鏍囬
  - 娴嬭瘯鎺掗櫎涓嶅寘鍚叧閿瘝鐨勬爣棰?
  - 娴嬭瘯澶у皬鍐欎笉鏁忔劅
  - 娴嬭瘯绌烘爣棰樺拰鐗规畩瀛楃
- **鍐呭鑾峰彇**:
  - 娴嬭瘯鎴愬姛鑾峰彇甯栧瓙鍐呭
  - 娴嬭瘯瑙ｆ瀽鍥炲鍒楄〃
  - 娴嬭瘯鐢ㄦ埛 ID 杩囨护
  - 娴嬭瘯 API 閿欒澶勭悊
  - Mock API 鍝嶅簲

**楠屾敹鏍囧噯**:
- 鎵€鏈夋祴璇曢€氳繃
- 瑕嗙洊鐜?鈮?90%
- Mock 浣跨敤姝ｇ‘

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.1, 2.2

---

### T31 鍗曞厓娴嬭瘯 - 鍐呭楠岃瘉涓庨鏍煎垎鏋?

**鏂板鏂囦欢**:
- `tests/test_ai_validation.py`
- `tests/test_ai_style_analysis.py`

**瑕嗙洊鑼冨洿**:
- **鍐呭楠岃瘉**:
  - 娴嬭瘯璇嗗埆鐪熷疄鎶藉甯?
  - 娴嬭瘯妫€娴?7 绉嶉挀楸肩壒寰?
  - 娴嬭瘯 JSON 瑙ｆ瀽閿欒澶勭悊
  - Mock Gemini API 鍝嶅簲
- **椋庢牸鍒嗘瀽**:
  - 娴嬭瘯闀垮害缁熻璁＄畻
  - 娴嬭瘯 9 绉嶈〃杈炬ā寮忚瘑鍒?
  - 娴嬭瘯璇皵鍒ゆ柇
  - 娴嬭瘯璇█椋庢牸鍒嗘瀽
  - 娴嬭瘯绌哄洖澶嶅垪琛?

**楠屾敹鏍囧噯**:
- 鎵€鏈夋祴璇曢€氳繃
- 瑕嗙洊鎵€鏈夊垎鏀?
- 杈圭晫鎯呭喌瀹屾暣

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.3, 2.5

---

### T32 鍗曞厓娴嬭瘯 - AI 鐢熸垚涓庨獙璇?

**鏂板鏂囦欢**:
- `tests/test_ai_generation.py`
- `tests/test_ai_validation_filter.py`

**瑕嗙洊鑼冨洿**:
- **AI 鐢熸垚**:
  - 娴嬭瘯鐢熸垚闀垮害鎺у埗
  - 娴嬭瘯椋庢牸妯′豢
  - 娴嬭瘯鍥炲瑕佹眰閬靛畧
  - 娴嬭瘯瓒呮椂澶勭悊
  - Mock Gemini API 璋冪敤
- **鍐呭楠岃瘉杩囨护**:
  - 娴嬭瘯闀垮害楠岃瘉
  - 娴嬭瘯 7 绉嶇姝㈡ā寮忚繃婊?
  - 娴嬭瘯鐩稿叧鎬ф鏌?
  - 娴嬭瘯鏅鸿兘鎴柇

**楠屾敹鏍囧噯**:
- 鎵€鏈夋祴璇曢€氳繃
- Mock 绛栫暐鍚堢悊
- 閿欒澶勭悊瀹屾暣

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.6, 2.7

---

### T33 鍗曞厓娴嬭瘯 - 鍥炲鍙戝竷

**鏂板鏂囦欢**: `tests/test_reply_publisher.py`

**瑕嗙洊鑼冨洿**:
- 娴嬭瘯璁よ瘉妫€鏌?
- 娴嬭瘯 CSRF Token 鑾峰彇
- 娴嬭瘯鏁版嵁鏍煎紡鍖?
- 娴嬭瘯 HTTP 鐘舵€佸鐞嗭細
  - 200: 鎴愬姛
  - 429: 棰戠巼闄愬埗
  - 403: 鏉冮檺閿欒
  - 422: 楠岃瘉閿欒
- 娴嬭瘯閲嶈瘯閫昏緫
- 娴嬭瘯鎸囨暟閫€閬?
- Mock HTTP 璇锋眰

**鏂板锛欳SRF 澶辨晥閲嶅彇鐢ㄤ緥**
- 422 invalid authenticity token 鈫?鍒锋柊 CSRF 鈫?閲嶈瘯鎴愬姛锛?
- 422 invalid authenticity token 鈫?鍒锋柊 CSRF 鈫?閲嶈瘯澶辫触 鈫?杩斿洖 invalid_csrf 骞跺仠姝紱
- 403 鍚?CSRF/鏈櫥褰曟彁绀?鈫?鍒锋柊 CSRF 鈫?閲嶈瘯涓€娆★紱
**新增：CSRF 失效重取用例**
- 422 invalid authenticity token → 刷新 CSRF → 重试成功；
- 422 invalid authenticity token → 刷新 CSRF → 重试失败 → 返回 invalid_csrf 并停止；
- 403 含 CSRF/未登录提示 → 刷新 CSRF → 重试一次；
- 会话 Cookie 变化（模拟重新登录）→ 首次发布前自动刷新 CSRF；
- 仅刷新一次：重复返回 invalid authenticity token 时不无限重试；
- 日志断言：包含 `csrf_refresh_attempted/csrf_refreshed/csrf_recovered` 等字段。

**鏂板鏂囦欢**:
- `tests/test_ai_reply_integration.py`
- `tests/test_ai_reply_e2e.py`

- **闆嗘垚娴嬭瘯**:
  - 娴嬭瘯浠庤瘑鍒埌鍙戝竷鐨勫畬鏁存祦绋?
  - 娴嬭瘯澶氬笘瀛愭壒閲忓鐞?
  - 娴嬭瘯棰戠巼鎺у埗鐢熸晥
  - 娴嬭瘯鐘舵€佹洿鏂版纭?
  - 娴嬭瘯閿欒鎭㈠
- CSRF 相关用例通过：包含“刷新一次成功/失败”两条路径，且无无限重试。
- **绔埌绔祴璇?*:
  - 浣跨敤鐪熷疄閰嶇疆锛堥渶瑕?API Key锛?
  - 娴嬭瘯鐪熷疄 API 璋冪敤
  - 楠岃瘉鍥炲鍙戝竷鎴愬姛锛堝彲閫夛紝闇€瑕佹祴璇曠幆澧冿級
  - 妫€鏌ュ洖澶嶈川閲?

**楠屾敹鏍囧噯**:
- 闆嗘垚娴嬭瘯鍏ㄩ儴閫氳繃
- 绔埌绔祴璇曟枃妗ｅ畬鏁达紙鍙墜鍔ㄦ墽琛岋級
- 閿欒鍦烘櫙瑕嗙洊
- CSRF 相关用例通过：包含“刷新一次成功/失败”两条路径，且无无限重试。

**闇€姹傚搴?*:
- `docs/AI_REPLY_REQUIREMENTS.md` 鈥?2.10, 绗節绔?娴嬭瘯闇€姹?

---

## 鎺ュ彛绾﹀畾锛堝疄鐜板弬鑰冿級

### 闃舵 1 鎺ュ彛

**linuxdo/source_aggregator.py**
```python
@dataclass
class MonitorSource:
    key: str
    type: str
    value: str
    interval_minutes: Optional[int] = None

def parse_sources(raw: str, base_url: str) -> List[MonitorSource]
def parse_intervals(raw: str, sources: List[MonitorSource]) -> Dict[str, int]
def build_candidate_urls(source: MonitorSource, base_url: str) -> List[str]
# 杩斿洖 6 鍏冪粍: (id, url, title, author_id, created_at, site)
def fetch_source_topics(source: MonitorSource, client: LinuxDoAPIClient) -> List[Tuple[int, str, str, Optional[int], Optional[str], str]]
# 杩斿洖 6 鍏冪粍鍒楄〃
def aggregate_sources(sources: List[MonitorSource], client: LinuxDoAPIClient, max_items: int) -> List[Tuple[int, str, str, Optional[int], Optional[str], str]]
```

**linuxdo/monitor_state.py**
```python
# 鐘舵€佸瓨鍌ㄦ娊璞″眰
class MonitorStateBackend(ABC):
    @abstractmethod
    def read_state(self) -> Dict[str, Any]: pass
    @abstractmethod
    def write_state(self, state: Dict[str, Any]) -> None: pass

# JSON 鏂囦欢瀛樺偍瀹炵幇锛堥粯璁わ級
class JsonStateBackend(MonitorStateBackend):
    def __init__(self, state_path: str)
    def read_state(self) -> Dict[str, Any]
    def write_state(self, state: Dict[str, Any]) -> None

# 宸ュ叿鍑芥暟
def get_state_path(lock_file_path: str) -> str
def get_state_backend(backend_type: str = 'json') -> MonitorStateBackend
def should_run(source: MonitorSource, now: datetime, intervals: Dict[str,int], global_interval: Optional[int], fallback_interval: int) -> bool

# 鏈潵鎵╁睍锛堝彲閫夊疄鐜帮級
# class SqliteStateBackend(MonitorStateBackend): ...
# class RedisStateBackend(MonitorStateBackend): ...
```

### 闃舵 2 鎺ュ彛

**linuxdo/lottery_detector.py**
```python
class LotteryPostDetector:
    def __init__(self, keywords: str)
    def is_lottery_post(self, title: str) -> bool
    def get_lottery_keywords(self) -> List[str]
```

**linuxdo/topic_content_fetcher.py**
```python
@dataclass
class Reply:
    user_id: int
    username: str
    content: str
    created_at: str

@dataclass
class TopicContent:
    topic_id: int
    title: str
    content: str
    replies: List[Reply]
    reply_count: int

class TopicContentFetcher:
    def __init__(self, api_client: LinuxDoAPIClient)
    async def fetch_topic_content(self, topic_id: int) -> Optional[TopicContent]
    # 鏀寔鎸?user_id 鍜?username 杩囨护
    def should_skip_author(self, user_id: Optional[int], username: Optional[str]) -> bool
    def has_enough_replies(self, reply_count: int) -> bool
```

**linuxdo/ai_reply_generator.py**
```python
@dataclass
class ContentValidation:
    is_lottery_related: bool
    is_phishing: bool
    reason: str

@dataclass
class ReplyRequirements:
    has_requirements: bool
    requirements_text: str
    key_points: List[str]

@dataclass
class ReplyStyleAnalysis:
    avg_length: int
    median_length: int
    common_patterns: List[str]
    tone: str
    has_emojis: bool
    has_mentions: bool
    language_style: str

class AIReplyGenerator:
    def __init__(self)
    async def validate_content(self, topic_content: TopicContent) -> ContentValidation
    async def extract_reply_requirements(self, content: str) -> ReplyRequirements
    async def generate_reply(self, topic_content: TopicContent, requirements: Optional[ReplyRequirements]) -> Optional[str]
    def _analyze_reply_style(self, replies: List[Reply]) -> ReplyStyleAnalysis
    async def _generate_with_ai(self, prompt: str, topic_id: Optional[int]) -> Optional[str]
    def _validate_and_filter_reply(self, reply_content: str, topic_id: Optional[int]) -> Optional[str]
```

**linuxdo/reply_publisher.py**
```python
@dataclass
class PublishResult:
    success: bool
    post_id: Optional[int] = None
    error_message: Optional[str] = None
    retry_after: Optional[int] = None

class ReplyPublisher:
    def __init__(self, api_client: Optional[LinuxDoAPIClient])
    async def publish_reply(self, topic_id: int, content: str) -> PublishResult
    async def _ensure_authentication(self) -> bool
    async def _ensure_csrf_token(self) -> bool
    def _prepare_reply_data(self, topic_id: int, content: str) -> Dict
    async def _publish_with_retry(self, reply_data: Dict) -> PublishResult
```

**linuxdo/ai_reply_manager.py**
```python
# 瀹氫箟 AIReplyPostData 绫诲瀷 (TypedDict 鐢ㄤ簬绫诲瀷鎻愮ず)
class AIReplyPostData(TypedDict):
    db_id: int                   # 鏁版嵁搴撹 id锛堢敤浜庢洿鏂扮姸鎬侊級
    topic_id: int                # 璁哄潧涓婚 id锛堢敤浜?API 璋冪敤锛?
    url: str                     # 瀹屾暣甯栧瓙 URL
    title: str                   # 甯栧瓙鏍囬
    author_id: Optional[int]     # 浣滆€?ID

class AIReplyManager:
    def __init__(self, api_client: Optional[LinuxDoAPIClient])
    # 鎺ユ敹 DB 鏌ヨ鐨?5 鍏冪粍鍒楄〃: (db_id, url, title, topic_id, author_id)
    # 娉ㄦ剰锛氳繖涓嶆槸鑱氬悎灞傜殑 6 鍏冪粍锛岃€屾槸 storage.fetch_posts_for_ai_reply() 杩斿洖鐨勬牸寮?
    async def process_lottery_posts(self, posts: List[Tuple[int, str, str, int, Optional[int]]]) -> int
    # 鍗曞笘澶勭悊锛氬尯鍒?db_id 鍜?topic_id
    async def _process_single_post(self, db_id: int, topic_id: int, url: str, title: str, author_id: Optional[int]) -> bool
    async def _fetch_topic_content(self, topic_id: int) -> Optional[TopicContent]
    def _should_reply_to_post(self, topic_content: TopicContent) -> bool
    async def _generate_reply(self, topic_content: TopicContent) -> Optional[str]
    async def _publish_reply(self, topic_id: int, reply_content: str) -> PublishResult
    def _can_reply_now(self) -> bool
    def get_stats(self) -> Dict[str, Any]
```

**linuxdo/storage.py (鎵╁睍)**
```python
# 鏇存柊 AI 鍥炲鐘舵€侊紙浣跨敤鏁版嵁搴撹 id锛?
def update_ai_reply_status(post_id: int, status: str, content: Optional[str] = None) -> None
    """
    Args:
        post_id: 鏁版嵁搴撹 id (posts 琛ㄧ殑涓婚敭)
        status: 'pending' | 'replied' | 'skipped' | 'failed'
        content: 鍥炲鍐呭锛堝彲閫夛級
    """

# 杩斿洖 5 鍏冪粍鍒楄〃: (db_id, url, title, topic_id, author_id)
# 娉ㄦ剰锛氳繖鏄?AI 鍥炲绠＄悊鍣ㄧ殑杈撳叆鏍煎紡锛屼笌鑱氬悎灞傜殑 6 鍏冪粍涓嶅悓
def fetch_posts_for_ai_reply(limit: int = 100) -> List[Tuple[int, str, str, int, Optional[int]]]
    """
    浠庢暟鎹簱鑾峰彇寰呭鐞嗙殑甯栧瓙锛堝凡閫氱煡浣嗘湭 AI 鍥炲锛?

    Returns:
        List of tuples: (db_id, url, title, topic_id, author_user_id)
        - db_id: 鏁版嵁搴撹 id锛堢敤浜庢洿鏂扮姸鎬侊級
        - url: 甯栧瓙 URL
        - title: 甯栧瓙鏍囬
        - topic_id: 璁哄潧涓婚 id锛堢敤浜?API 璋冪敤锛?
        - author_user_id: 浣滆€呯敤鎴?id (鍙兘涓?None)

    SQL: SELECT id, url, title, topic_id, author_user_id
         FROM posts
         WHERE status='notified' AND ai_reply_status IS NULL AND topic_id IS NOT NULL
    """
```

---

## 椋庨櫓涓庣紦瑙?

### 闃舵 1 椋庨櫓
- **澶氭簮瀵艰嚧鎬绘姄鍙栭噺澧炲ぇ** 鈫?鎸夋簮棰戞帶涓庤仛鍚堝眰缁熶竴鎴柇锛涢粯璁や笉鍚敤澶氭簮
- **JSON 鎺ュ彛鍙樺寲** 鈫?鑷姩鍥為€€ HTML锛涜褰曟姄鍙栨柟寮忎笌鍥為€€娆℃暟
- **婧愯В鏋愯鍒?* 鈫?涓ユ牸鏍￠獙 + 璀﹀憡锛屼笉鑷姩瀹归敊鍐欏叆閰嶇疆
- **鈿狅笍 鐩戞帶鐘舵€佸瓨鍌紙鏈湴 JSON锛?* 鈫?
  - **鍗曞疄渚嬮儴缃插亣璁?*: 褰撳墠鏂规浣跨敤鏈湴 JSON 鏂囦欢瀛樺偍 `last_run_at` 鐘舵€?
  - **澶氬疄渚嬮闄?*: 濡傞渶澶氬疄渚嬮儴缃诧紝鍙兘瀛樺湪绔炴€佹潯浠?
  - **缂撹В鏂规**:
    - 鏂囨。涓槑纭爣娉?寤鸿鍗曞疄渚嬮儴缃?
    - 鍙€夛細鎻愪緵 SQLite 鎴?Redis 鍏变韩瀛樺偍鏂规

### 闃舵 2 椋庨櫓
- **AI 鐢熸垚鍐呭涓嶈嚜鐒?* 鈫?娣卞害椋庢牸鍒嗘瀽 + 澶氬眰楠岃瘉 + 绂佹妯″紡杩囨护
- **閽撻奔璐磋鍒?* 鈫?7 绉嶇壒寰佹娴?+ 浜哄伐澶嶆煡鏈哄埗锛堝彲閫夛級
- **API 閰嶉瓒呴檺** 鈫?閿欒妫€娴?+ 绔嬪嵆鍋滄 + 閫氱煡绠＄悊鍛?
- **鍥炲杩囦簬棰戠箒** 鈫?涓ユ牸棰戠巼鎺у埗 + 鏃堕棿闂撮殧 + 姣忔鍥炲鍚庡欢杩?
- **璐﹀彿琚皝绂?* 鈫?閬靛畧璁哄潧瑙勫垯 + 妯′豢鐪熷疄鐢ㄦ埛琛屼负 + 淇濆畧閰嶇疆寤鸿
- **鈿狅笍 骞跺彂妯″瀷锛堜覆琛屾墽琛岋級**:
  - **鎵€鏈?AI 璋冪敤涓茶鎵ц**: 閬垮厤 API 棰戠巼闄愬埗 (429 閿欒)
  - **鎵€鏈夊洖澶嶅彂甯冧覆琛屾墽琛?*: 閬垮厤璁哄潧棰戠巼闄愬埗
  - **鍥炲闂村鍔?2 绉掑欢杩?*: 妯℃嫙鐪熷疄鐢ㄦ埛琛屼负
  - 鏂囨。涓槑纭鏄?涓嶆敮鎸佸苟鍙戝洖澶?

---

## 寤鸿鎵ц椤哄簭

### 绗?1-2 鍛? 鏁版嵁閲囬泦鍩虹
```
T1-T3: 閰嶇疆涓庤В鏋?
T4-T6: 绔偣涓庢姄鍙?
T7-T8: 鑱氬悎涓庡鎺?
```

### 绗?3 鍛? 鏁版嵁閲囬泦瀹屽杽
```
T9-T10: 棰戠巼鎺у埗涓庢棩蹇?
T11-T13: 娴嬭瘯涓庢枃妗?
```

### 绗?4 鍛? AI 鍥炲鍩虹
```
T14-T16: 璇嗗埆涓庨獙璇?
T28-T29: 鏁版嵁搴撲笌閰嶇疆
```

### 绗?5-6 鍛? AI 鍥炲鏍稿績
```
T17-T18: 椋庢牸鍒嗘瀽
T19-T21: AI 鐢熸垚
T22-T24: 鍥炲鍙戝竷
```

### 绗?7 鍛? 宸ヤ綔娴佹暣鍚?
```
T25-T27: 鏉′欢妫€鏌ヤ笌棰戠巼鎺у埗
鏁翠綋璋冭瘯
```

### 绗?8 鍛? 娴嬭瘯涓庝紭鍖?
```
T30-T34: 瀹屾暣娴嬭瘯
鎬ц兘浼樺寲
鏂囨。瀹屽杽
```

**鎬昏**: 7-9 鍛?

---

## 蹇€熸鏌ユ竻鍗曪紙寮€鍙戝畬鎴愬悗锛?

### 闃舵 1 妫€鏌?
- [ ] 鏈厤缃?`LINUXDO_MONITOR_SOURCES` 鏃讹紝琛屼负涓庣幇鐘朵竴鑷?
- [ ] 涓夌被绀轰緥婧愬彲鎶撳彇锛汮SON 涓嶅彲鐢ㄦ椂鑷姩鍥為€€ HTML
- [ ] 鎸夋簮棰戠巼涓庡叏灞€棰戠巼浼樺厛绾ф纭細鎸夋簮 > `LINUXDO_SCRAPE_INTERVAL_MINUTES` > `SCRAPE_INTERVAL_MINUTES`
- [ ] 鑱氬悎鍚庡幓閲?鎺掑簭/鎴柇姝ｇ‘锛涜緭鍑?6 鍏冪粍 `(id, url, title, author_id, created_at, site)` 涓庝笅娓稿吋瀹?
- [ ] 鎵€鏈夋簮閮芥坊鍔?`site="linuxdo"` 瀛楁
- [ ] HTML 鍥為€€鏃?`author_id` 鍜?`created_at` 鍙兘涓?None锛屼笅娓告纭鐞?
- [ ] 鍗曞厓涓庨泦鎴愭祴璇曢€氳繃锛涙棩蹇楀彲杩芥函姣忎釜婧愮殑绛栫暐涓庣粨鏋?

### 闃舵 2 妫€鏌?
- [ ] 鎶藉璇嗗埆鍑嗙‘锛屽叧閿瘝閰嶇疆鐢熸晥
- [ ] 鍐呭楠岃瘉鏈夋晥锛岄挀楸兼娴嬪伐浣滄甯?
- [ ] AI 鐢熸垚鐨勫洖澶嶈嚜鐒讹紝涓嶆毚闇?AI 鐗瑰緛
- [ ] 鍥炲椋庢牸涓庣幇鏈夊洖澶嶇浉浼?
- [ ] 鍥炲鎴愬姛鍙戝竷鍒拌鍧?
- [ ] 棰戠巼鎺у埗鐢熸晥锛岄伒瀹堟暟閲忓拰鏃堕棿闄愬埗
- [ ] 鏁版嵁搴撶姸鎬佹洿鏂版纭?
- [ ] 鎵€鏈夋祴璇曢€氳繃锛堝崟鍏?+ 闆嗘垚 + 绔埌绔級
- [ ] 鏃ュ織瀹屾暣锛屽彲杩芥函姣忎釜鍐崇瓥鐐?
- [ ] 閰嶇疆鏂囨。瀹屾暣锛岀ず渚嬪彲鐢?

---

## 闇€姹傛枃妗ｅ搴斿叧绯?

瀹屾暣鐨勯渶姹傚搴斿叧绯昏鍙傝€?`docs/AI_REPLY_REQUIREMENTS.md`

### 鏍稿績瀵瑰簲
- **闃舵 1 (T1-T13)** 鈫?闇€姹?3.6 鐩戞帶婧愪笌杞閰嶇疆
- **闃舵 2 (T14-T34)** 鈫?闇€姹?2.1-2.10 鏍稿績鍔熻兘妯″潡 + 绗笁绔犻厤缃渶姹?+ 绗洓绔犳暟鎹簱闇€姹?

---

**璁″垝鐗堟湰**: v1.3 - Complete (鏁版嵁妯″瀷宸蹭慨姝?
**鍒涘缓鏃ユ湡**: 2025-10-12
**鏈€鍚庢洿鏂?*: 2025-10-12
**鍩轰簬闇€姹?*: [docs/AI_REPLY_REQUIREMENTS.md](AI_REPLY_REQUIREMENTS.md) v1.1
**棰勮宸ユ湡**: 7-9 鍛?
**浠诲姟鎬绘暟**: 34 涓嫭绔嬩换鍔?

### 鍙樻洿璁板綍
- **v1.3 (2025-10-12)** - 鏁版嵁妯″瀷淇涓庡叧閿姛鑳借ˉ鍏?
  - 鉁?**P0 淇**: 閲嶆柊璁捐 AIReplyManager 鏁版嵁缁撴瀯
    - 鏄庣‘鍖哄垎 `db_id`锛堟暟鎹簱琛?id锛夊拰 `topic_id`锛堣鍧涗富棰?id锛?
    - AIReplyManager 杈撳叆鏀逛负 5 鍏冪粍锛歚(db_id, url, title, topic_id, author_id)`
    - 鎵€鏈夋暟鎹簱鎿嶄綔浣跨敤 `db_id`锛屾墍鏈?API 璋冪敤浣跨敤 `topic_id`
    - 娣诲姞 `AIReplyPostData` TypedDict 鏄庣‘瀛楁璇箟
  - 鉁?**P1 淇**: 鏀寔鎸夌敤鎴峰悕璺宠繃
    - `should_skip_author(user_id, username)` 鏀寔鍙屽弬鏁?
    - `AI_REPLY_SKIP_USERS` 鏀寔绾暟瀛楋紙user_id锛夊拰瀛楃涓诧紙username锛夋贩鍚?
  - 鉁?**P1 淇**: 娣诲姞 GOOGLE_API_KEY 閰嶇疆
    - 鍦?T29 涓坊鍔?`google_api_key` 閰嶇疆璇诲彇锛堝繀濉級
    - 鍦?T21 涓坊鍔?API Key 鍒濆鍖栧拰鏍￠獙
    - 鍦?config_validator 涓坊鍔犲繀濉鏌?
  - 鉁?**P2 淇**: DB 杩佺Щ娣诲姞瀛樺湪鎬ф鏌?
    - 浣跨敤 `PRAGMA table_info` 妫€鏌ュ垪鏄惁瀛樺湪
    - 浣跨敤 `CREATE INDEX IF NOT EXISTS` 閬垮厤閲嶅鍒涘缓绱㈠紩
    - 鏀寔閲嶅杩愯杩佺Щ鑴氭湰
  - 鉁?**P2 璇存槑**: 鏄庣‘ created_at 鍛藉悕
    - 鑱氬悎灞?6 鍏冪粍涓殑 `created_at` 鏄笘瀛愬垱寤烘椂闂?
    - 鏁版嵁搴撲腑鐨?`created_at` 鏄鍒涘缓鏃堕棿锛堝鏈夛級锛屼娇鐢?`post_created_at` 瀛樺偍甯栧瓙鏃堕棿
  - 鉁?鏇存柊鎵€鏈夋帴鍙ｇ害瀹氬弽鏄犳纭殑鏁版嵁缁撴瀯

- **v1.2 (2025-10-12)** - 瀹炵幇缁嗚妭瀹屽杽:
  - 鉁?**P0 淇**: 鍦?T1/T2 涓坊鍔?`LINUXDO_MAX_NEW_ITEMS_PER_RUN` 閰嶇疆璇诲彇涓庢牎楠?
  - 鉁?**P1 淇**: 缁熶竴鍛藉悕涓?`ai_reply_max_per_run`锛堟槧灏?AI_REPLY_MAX_PER_RUN锛?
  - 鉁?**P1 淇**: 缁熶竴鏁版嵁褰㈡€佷负 6 鍏冪粍锛孴ypedDict 浠呬綔绫诲瀷鎻愮ず
  - 鉁?**P1 淇**: 鏄庣‘ DB 鏌ヨ鏃?site 瀛楁濉厖绛栫暐锛堢‖缂栫爜鎴栦粠琛ㄤ腑璇诲彇锛?
  - 鉁?**P2 淇**: 鏇存柊 Gemini 鍙傛暟鍚嶄负 `max_output_tokens`锛堥潪 max_tokens锛?
  - 鉁?**P2 琛ュ厖**: 娣诲姞 Gemini API 鍙傛暟鏄犲皠琛ㄥ拰鑼冨洿鏍￠獙
  - 鉁?**P1 澧炲己**: 鍦?T9 涓坊鍔犵姸鎬佸瓨鍌ㄦ娊璞″眰璁捐锛堟敮鎸佹湭鏉ユ墿灞曞埌 SQLite/Redis锛?

- **v1.1 (2025-10-12)** - 鏁版嵁缁撴瀯淇:
  - 鉁?淇鏁版嵁缁撴瀯锛? 鍏冪粍 鈫?6 鍏冪粍 `(id, url, title, author_id, created_at, site)`
  - 鉁?鏄庣‘ HTML 鍥為€€鏃?`author_id` 鍜?`created_at` 鍙兘涓?None
  - 鉁?娣诲姞 TypedDict `PostData` 绫诲瀷瀹氫箟浠ユ槑纭瓧娈佃涔?
  - 鉁?鏇存柊 T5, T7, T8, T26 浠诲姟瀹氫箟
  - 鉁?鏇存柊鎺ュ彛绾﹀畾鍜屾鏌ユ竻鍗?
  - 鉁?琛ュ厖骞跺彂妯″瀷璇存槑锛堟墍鏈?AI 璋冪敤涓茶鎵ц锛?

- **v1.0 (2025-01-12)**: 鍒濆鐗堟湰锛堝凡搴熷純锛?



