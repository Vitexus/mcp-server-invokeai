---
name: invokeai-video
description: Výroba videa z obrázku (Wan 2.2 I2V, LTX-2.5 s prvním a posledním snímkem) v InvokeAI přes MCP server invokeai - scénář záběrů, parametry, spuštění renderu, předání odkazu ke stažení a zveřejnění na Mastodonu. Použij, když uživatel chce video, animaci obrázku, scénář záběrů nebo se ptá na stav či nastavení renderu.
---

# Video v InvokeAI

InvokeAI umí jen **video z obrázku**, ne z pouhého textu.
Render spouští nástroj `generate_video`. Modely:

- **Wan 2.2** (výchozí): jen první snímek, beze zvuku, `4n+1` snímků, nejvýš 81 (asi 5 s), 16 fps.
- **LTX-2.5** (`model="ltx-2.5"`): se zvukem, umí i poslední snímek (`last_image_path`,
  model se pak zvolí sám). `8n+1` snímků, nejvýš 121, 24 fps, rozměry po 32.
  Změřeno jen 576×576 a 49 snímků (asi 4,5 min). Když se první a poslední snímek
  hodně liší, vznikne uprostřed střih; ať na sebe navazují (např. druhý přes `img2img`).

Údaje o době renderu a parametrech níže platí pro Wan 2.2.

## Nástroje

| Nástroj | K čemu |
| --- | --- |
| `get_queue_status` | zda InvokeAI zrovna počítá |
| `list_models` | modely na obrázky (`main`, jiné než `wan`) a jejich `model_key` |
| `generate_image`, `img2img` | výroba nebo úprava prvního snímku |
| `generate_video` | zadání renderu; hned vrátí `batch_id` |
| `get_generation_result` | čekání na výsledek, náhled, odkaz |

## Postup

1. Zeptej se najednou jen na to, co chybí: první snímek, co se má hýbat (scéna,
   kamera), délka, na šířku nebo na výšku, zkouška nebo výsledná verze.
2. Sestav scénář po záběrech. Jeden záběr = jeden obrázek + jeden pohyb.
   Delší příběh rozděl na záběry.
3. Ukaž první snímek a nech ho schválit; chybu v něm video neopraví.
4. Zkontroluj prompt: jeden pohyb a jedna kamera, ostatní děje patří do
   dalšího záběru.
5. Ukaž prompt, parametry a očekávanou dobu renderu. Spusť až po potvrzení,
   pokud uživatel rovnou neřekl, ať to spustíš. Výchozí je **zkouška 33
   snímků**. 81 snímků spusť jen po výslovném potvrzení uživatele, který ví,
   že to může trvat hodiny (platí i tehdy, když řekl, ať to spustíš).
6. Zavolej `get_queue_status`. Když se počítá, řekni, že úloha bude čekat.
7. Zavolej `generate_video` s vlastním `idempotency_key` (např.
   `kocka-zaber1-v1`) a zapamatuj si `batch_id`.
8. Vyzvedni výsledek přes `get_generation_result` (viz Čekání a stav).
9. Porovnej náhled (snímky od začátku do konce) se scénářem, otevřeně řekni,
   co ve videu chybí, a předej odkaz ke stažení.

## První snímek

`image_path` přijímá jedno ze dvou:

- **`image_name`** z předchozího `generate_image` / `img2img`, nebo obrázku
  nahraného ve webovém rozhraní InvokeAI,
- **cestu k souboru na serveru, kde běží MCP server.** U serveru za mcprack
  to není počítač uživatele. Obrázek odjinud nahraj přes `upload_image` a použij
  vrácené `image_name`: má-li veřejný odkaz, dej ho do `image_url` (server si ho
  stáhne sám, nejvýš 20 MiB), jinak pošli zmenšenou kopii v `data_base64`
  (nejvýš 2 MiB). Když nejde ani jedno, požádej uživatele, ať obrázek nahraje
  do InvokeAI a `image_name` pošle.

Obrázek vyrob v poměru stran videa: k 832×480 např. 1216×704 nebo 1344×768,
na výšku 704×1216 nebo 768×1344.

Výchozí model nemusí složitější scénu zvládnout. Přes `list_models` vyber
fotorealistický SDXL model (např. RealVisXL) a předej jeho `model_key`; klíč se
liší podle instance. Prompt piš krátký a konkrétní. Osvědčilo se: 1216×704,
`steps` 30, `cfg_scale` 6, `scheduler` `dpmpp_2m_k`.

## Parametry

| Parametr | Výchozí | Poznámka |
| --- | --- | --- |
| `width` × `height` | 832×480 | násobky 16, 256–1280; na výšku 480×832 |
| `num_frames` | 33 (2 s) | tvar 4n+1: 49 = 3 s, 81 = 5 s |
| `fps` | 16 | 8–30 |
| `steps` | 4 | instalovaná LoRA je na 4 kroky, neměň |
| `seed` | náhodný | při ladění promptu zadej pevný |

Modely, VAE a LoRA vybírá server sám.

### Doba renderu (832×480)

| Snímků | Doba |
| --- | --- |
| 33 (2 s) | řádově 12–20 minut |
| 49, 65 | nezměřeno |
| 81 (5 s) | přes 3 hodiny (jedno měření, 28. 12. 2026) |

Doba roste mnohem rychleji než počet snímků; neodhaduj ji úměrou. Větší
rozlišení ji dál prodlouží. Grafickou paměť sdílí s LLM serverem, ten se během
renderu může zpomalit. Před delším záběrem udělej 2s zkoušku se stejným seedem.

## Čekání a stav

- Jedno volání `get_generation_result` čeká nejvýš 25 s. Po zadání 33 snímků
  se ptej po několika minutách, po zadání 81 snímků zhruba po 20–30 minutách.
  Když neumíš čekat mezi voláními, napiš uživateli `batch_id`, skonči a stav
  zjisti, až se zeptá.
- `Estimated time left` je přepočet z hotových videí. Když byla kratší než
  zadané, je odhad silně podhodnocený (22 minut místo více než 3 hodin).
  Uživateli ho předávej jen s touto výhradou.
- Procenta u `Denoising` patří jen aktuálnímu kroku a při 4 krocích skáčou po
  25 %. Desítky minut na stejné hodnotě ani `taking longer than usual`
  neznamenají zaseknutí. Že se počítá, ověř přes `get_queue_status`
  (`in_progress: 1`).
- K odpovědi o běžící úloze může být přiložený mezisnímek (prostředek videa).
  Je nedokončený a zašuměný: nevydávej ho za výsledek. Když už teď ukazuje
  zjevně jiný obraz než zadání, řekni to uživateli.

## Opakování a chyby

- **Nikdy nezadávej render znovu jen proto, že ještě neskončil.** Volej
  `get_generation_result` se stejným `batch_id`.
- Když volání `generate_video` selže nebo vyprší, zopakuj ho se **stejným**
  `idempotency_key` a stejnými parametry; nic se nezařadí dvakrát.
- Nová verze záběru potřebuje **nový** klíč, jinak se vrátí ta stará.
- Když server klíče nepodporuje, ověř frontu přes `get_queue_status`, než
  zavoláš znovu bez klíče.
- Výsledek vyzvedni brzy po dokončení: prohledává se jen 50 nejnovějších
  položek fronty.

## Předání výsledku

- **`Download link`** (`…/invokeai-files/…/*.mp4`): dej ho uživateli celý
  i s dobou platnosti. Funguje bez přihlášení, takže ho může otevřít kdokoli,
  kdo ho dostane; upozorni na to.
- **`Video URL`** míří do vnitřní sítě a chce přihlášení do InvokeAI. Nevydávej
  ho za odkaz ke stažení.
- Když odkaz ke stažení ve výsledku není (provozovatel ho nepovolil), video je
  v galerii InvokeAI pod `Video Name`.
- `include_media`: nech `preview`. `inline` vloží celé MP4 a stojí mnoho tokenů.

## Zveřejnění na Mastodonu

Jen když ho uživatel chce. Před odesláním nech potvrdit text, alt text
a viditelnost.

1. `media_post`: `file_path` jsou poslední dvě části odkazu ke stažení
   (`<kód>/<název>.mp4`), `description` je alt text.
2. `status_post` s `media_ids` z předchozího kroku.

Funguje to, jen když správce nastavil `MASTODON_MEDIA_ROOT` na složku
`directory` z `/etc/mcp-server-invokeai/share.json` a oba servery běží na
stejném stroji. Když `media_post` soubor odmítne nebo odkaz ke stažení není,
video takto zveřejnit nejde: předej odkaz a řekni proč. Po vypršení odkazu
soubor zmizí, takže nahrávej včas.

## Prompt

Piš anglicky. Popisuj **pohyb**, ne to, co už je na obrázku vidět:
`<co se hýbe a jak>, <co dělá kamera>, <nálada / tempo>`

Příklad: `clouds drift slowly across the sky, the tree sways gently in the wind,
calm cinematic motion`

Na 2 s patří jeden pohyb. Více dějů v jednom záběru model míchá dohromady.

| Scénář | Pohyb | Kamera | Délka |
| --- | --- | --- | --- |
| Oživená krajina | mraky, voda, listí | `static camera` | 2–3 s |
| Produkt | pomalé otočení, odlesky | `slow orbit around the object` | 3 s |
| Portrét | mrknutí, lehký úsměv, vlasy ve větru | `slow push in` | 2 s |
| Úvod videa | mlha, světlo | `slow dolly forward` | 5 s |
