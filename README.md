# cb-watch

Une web app pour iPhone, sobre, en trois onglets.

**Marché** (onglet principal)
- **Alertes** : seulement ce qui mérite l'attention.
  - Un indice bouge de plus de 2 %, ou le VIX dépasse 25.
  - Le seuil de soft call d'une CB suivie est proche ou franchi, ou sa conversion contingente s'ouvre.
  - Un put, l'ouverture d'un call ou la maturité arrive dans moins de 90 jours.
  - Le sous-jacent d'une CB suivie bouge de plus de 5 %.
- **Marchés** : S&P 500, Nasdaq 100, Euro Stoxx 50, VIX, EUR/USD, Bitcoin, or, Brent, HYG ; taux US 2 et 10 ans et pente 2-10 ans (courbe officielle du Trésor) ; taux EUR 10 ans AAA (courbe BCE).
- **À la une — macro** : cinq grands titres du jour, uniquement de sources reconnues (Reuters, Bloomberg, FT, WSJ, CNBC, AP, Les Echos…).

**Portefeuille**
- Tu saisis le ticker (avec autocomplétion sur environ 580 actions : S&P 500, CAC 40, Euro Stoxx 50), la quantité et le prix de revient unitaire.
- L'app calcule la valeur, la plus- ou moins-value latente et la variation du jour, par ligne et pour le total en euros, au change du jour.
- Un nouvel achat sur une ligne existante recalcule le PRU.
- **Tes positions ne quittent jamais le téléphone** : elles sont gardées dans le stockage de l'app, et seuls les cours sont publiés.

**CB**
- **Opérations sur convertibles** : émissions annoncées ou placées, remboursements anticipés, rachats et échanges, filtrables. Chaque fiche donne :
  - l'entreprise et un **court pitch** : le paragraphe « About » du communiqué officiel, sinon la description Yahoo Finance ;
  - le secteur et la capitalisation ;
  - les **modalités** lisibles : montant, coupon, échéance, prime, prix de conversion ;
  - des **liens** : communiqué officiel, dépôt auprès du régulateur (SEC), articles de presse, site de l'entreprise.

  Sources : la presse (Google News, en anglais et en français, ce qui couvre aussi l'Europe et l'Asie) et, avec `SEC_USER_AGENT`, les 8-K déposés à la SEC.

  Les petites opérations sont écartées : capitalisation sous 500 M$, ou montant sous 100 M$ quand l'émetteur est inconnu.
- **Mes CB** : pour chaque obligation de la bibliothèque `cbresearch`, le cours frais du sous-jacent, le prix modèle TF, la parité, la prime, le delta et la prochaine échéance contractuelle.

Les nouveautés importantes arrivent en **notification push** par l'app gratuite **ntfy** : nouvelles alertes, nouvelles émissions, placements et remboursements de CB. Un **widget** d'écran d'accueil est possible avec l'app gratuite **Scriptable**. Il n'y a pas d'app native, donc aucun compte développeur Apple n'est nécessaire.

```
python -m cbwatch run      →  site/data/brief.json  →  la web app (site/) le lit
        │                                              ├─ iPhone : Safari → « Sur l'écran d'accueil »
        └─ ntfy.sh  →  notification sur l'iPhone       └─ widget Scriptable
```

## 1. Tester tout de suite sur le Mac et l'iPhone

```bash
cd ~/Documents/Projects/Python/cb-watch
source .venv/bin/activate          # environnement déjà créé
python -m cbwatch run --no-notify  # calcule le brief (1 à 2 minutes)
python -m cbwatch serve            # affiche l'adresse à ouvrir depuis l'iPhone
```

1. Branche l'iPhone sur le **même Wi-Fi** que le Mac.
2. Ouvre dans Safari l'adresse affichée, par exemple `http://192.168.178.67:8000`.
3. Touche le bouton Partager, puis **« Sur l'écran d'accueil »** : l'app s'ouvre alors en plein écran, avec son icône.

Ce mode local sert à tester. L'app ne fonctionne que si le Mac est allumé et sur le même réseau. Pour l'avoir partout, voir l'étape 4.

Si l'environnement est à recréer, garde-le **hors du dossier Documents** : la synchronisation iCloud y cache les fichiers `.pth`, que Python 3.14 ignore alors (« No module named cbwatch »). `.venv` est un lien vers `~/venvs/cb-watch`, comme pour cbresearch.

```bash
python3.14 -m venv ~/venvs/cb-watch && ln -sfn ~/venvs/cb-watch .venv
.venv/bin/pip install -e "../CONVERTIBLE_BOND_RESEARCH[market]" -e ".[dev]"
```

## 2. Notifications push (ntfy)

1. Installe **ntfy** depuis l'App Store (gratuit).
2. Choisis un **nom de sujet long et imprévisible**, par exemple `cbwatch-7f3k9q2xw81m`.
   - Sur ntfy.sh, quiconque connaît le nom du sujet peut lire les messages : ce nom sert de mot de passe.
3. Dans l'app ntfy, touche **+** et abonne-toi à ce sujet.
4. Lance le calcul avec ce sujet :

   ```bash
   export NTFY_TOPIC="cbwatch-7f3k9q2xw81m"
   python -m cbwatch run --digest
   ```

Le premier passage mémorise les alertes en cours dans `state/state.json` sans les envoyer. Ensuite, seules les **nouveautés** sont poussées :

- les alertes « Important » et « À surveiller » ;
- les émissions et les remboursements de CB, ainsi que tout dépôt d'un émetteur suivi.

Les alertes « Info » restent dans l'app. Au-delà de 5 nouveautés, les suivantes sont regroupées dans un seul message. `--digest` ajoute le résumé du jour : une ligne de marchés et le nombre d'alertes.

## 3. Veille EDGAR (SEC)

La SEC exige que chaque requête automatique indique un nom et une adresse e-mail. Renseigne les tiens, sur ton Mac uniquement :

```bash
export SEC_USER_AGENT="Prénom Nom ton@email"
python -m cbwatch run --no-notify
```

Sans cette variable, la section « Veille CB » affiche « désactivée » et le reste fonctionne normalement.

## 4. Mise en ligne gratuite (GitHub Actions + GitHub Pages)

Le workflow `.github/workflows/daily.yml` fait tourner le calcul **sur les serveurs de GitHub** les jours ouvrés :

- à 6 h 15 UTC (7 h 15 à Paris l'hiver, 8 h 15 l'été), avec le résumé du matin ;
- à 21 h 30 UTC, après la clôture américaine.

Il enregistre l'état, publie l'app sur GitHub Pages et envoie les notifications. Le Mac peut donc rester éteint.

1. Crée un dépôt GitHub **public** `cb-watch` et pousse ce dossier. GitHub Pages est gratuit pour un dépôt public. Pour un dépôt privé, il faut un compte Pro.
   - Le brief publié contient les cours, les prix modèle et la liste des CB suivies, rien de personnel.
2. Dans **Settings → Pages**, choisis la source **GitHub Actions**.
3. Dans **Settings → Secrets and variables → Actions** :
   - Secret `NTFY_TOPIC` : ton sujet ntfy.
   - Secret `SEC_USER_AGENT` : « Prénom Nom ton@email ». Les secrets ne sont jamais affichés dans les journaux.
   - Variable `SITE_URL` : `https://<ton-compte>.github.io/cb-watch/`. C'est le lien ouvert quand on touche une notification.
4. Dans l'onglet **Actions**, ouvre « cb-watch daily », puis **Run workflow** pour un premier essai.
5. Sur l'iPhone, ouvre `https://<ton-compte>.github.io/cb-watch/` dans Safari, puis Partager → « Sur l'écran d'accueil ».
   - En HTTPS, l'app s'ouvre aussi hors connexion, avec le dernier brief reçu.

Le workflow récupère `cbresearch` depuis le dépôt public `martin-bod/Convertible_Bonds_Research`. Il utilise donc les term sheets et les derniers snapshots **poussés** sur GitHub.

GitHub ne garantit pas les horaires planifiés : un passage peut être retardé de plusieurs heures, voire sauté (22/12 : le passage du soir est parti à 2 h 49 UTC, celui du matin n'est jamais parti). La publication est réessayée une fois après une minute si l'API GitHub échoue.

### Lancer un calcul depuis l'app (bouton ↻)

Sans réglage, le bouton ↻ relit seulement le dernier brief publié. Avec un jeton GitHub, il lance aussi un calcul, puis guette le nouveau brief et l'affiche dès qu'il est publié (3 à 4 minutes, « calcul en cours… » sous le titre).

1. Sur GitHub : **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
   - *Repository access* : **Only select repositories** → `cb-watch`.
   - *Permissions → Repository permissions → Actions* : **Read and write**. Rien d'autre.
   - Une date d'expiration, par exemple un an.
2. Dans l'app, **appui long** sur ↻, colle le jeton, valide. Un nouvel appui long, champ vide, l'efface.

Le jeton reste dans le stockage de l'app sur le téléphone, comme les positions. Il ne permet que de lancer et lire les workflows de `cb-watch`. Chaque calcul envoie ses notifications, comme un passage planifié.

## 5. Widget d'écran d'accueil (Scriptable)

1. Installe **Scriptable** (gratuit).
2. Crée un nouveau script et colles-y le contenu de `widget/cbwatch.js`.
3. Remplace `BRIEF_URL` par `https://<ton-compte>.github.io/cb-watch/data/brief.json`.
4. Sur l'écran d'accueil, appui long, **+**, Scriptable, taille moyenne, puis choisis le script.

Le widget affiche cinq marchés et l'alerte la plus importante. Un toucher ouvre l'app.

## Portefeuille : sauvegarde

Les positions sont gardées dans le stockage de l'app installée sur l'écran d'accueil, qui est séparé de celui de Safari. Saisis-les donc dans l'app installée.

Pour ne rien perdre, par exemple en cas de réinstallation ou de changement de téléphone, touche **Exporter** et colle le texte copié dans Notes. **Importer** restaure une sauvegarde.

Une action absente de l'univers (une valeur suisse, britannique ou canadienne, par exemple) s'ajoute dans `config.toml`, section `[portfolio]`, clé `extra`, avec son symbole Yahoo : `"NESN.SW"`, `"SHOP.TO"`. Ces cours deviennent publics avec le brief. Les quantités et prix de revient ne le deviennent jamais.

La liste des indices se régénère avec `scripts/build_universe.py`, à partir des pages Wikipedia des indices (voir l'en-tête du script).

## Réglages (`config.toml`)

- `[[markets]]` : les lignes du tableau. Elles sont de trois sortes :
  - `yahoo`, avec un symbole Yahoo Finance ;
  - `ust`, avec un tenor de la courbe du Trésor (`"2 Yr"`, `"10 Yr"`…) ;
  - `ecb`, avec une maturité en années.
- `[[bonds]]` : les CB suivies, par identifiant de `library/terms` dans cbresearch.
  - `market_price` (facultatif) est le prix clean observé. Il active le verdict cher ou bon marché.
- `[alerts]` : les seuils.
- `[edgar]` : la fenêtre de recherche et le nombre maximal d'annonces SEC.
- `[news]` : la veille presse (fenêtre, capitalisation et montant minimaux, nombre de fiches) et le nombre de titres macro.
- `[portfolio]` : l'univers d'actions et les tickers ajoutés.

## Limites

- Le **prix modèle** est indicatif. C'est le modèle TF (EDP de Crank–Nicolson), calculé sur une grille plus grossière que dans la GUI.
  - Seul le cours de l'action est rafraîchi. La volatilité, les taux et le spread de crédit viennent du **dernier snapshot** sauvegardé dans cbresearch.
  - Pour les mettre à jour, télécharge un nouveau snapshot dans la GUI cbresearch, puis pousse-le.
- Les données Yahoo Finance sont gratuites, sans garantie et parfois en retard.
- Les cours du portefeuille sont ceux du dernier calcul (7 h 15 et 22 h 30), pas du temps réel. Le total en euros convertit aussi le prix de revient au change du jour : la performance affichée ne contient donc pas l'effet de change.
- Les flux Google News sont réservés à un usage de lecteur personnel : l'app n'en reprend que les titres et les liens.
- La veille presse repose sur des mots-clés et des titres : une opération peut manquer, ou un titre être mal classé. Les liens permettent de vérifier.
- Les heures du cron sont en UTC. GitHub peut décaler un lancement de quelques minutes.

## Développement

```bash
.venv/bin/python -m pytest -q     # tests sans réseau
.venv/bin/ruff check . && .venv/bin/ruff format --check .
python scripts/make_icons.py      # régénère les icônes
```

| Module | Rôle |
|---|---|
| `markets.py` | tableau des marchés (yfinance, Trésor US, BCE) |
| `holdings.py` | valorisation des CB suivies (cbresearch) |
| `alerts.py` | règles d'alerte (fonctions pures) |
| `edgar.py` | recherche plein texte EDGAR et lecture des communiqués |
| `news.py` | presse : opérations CB et titres macro (Google News) |
| `companies.py` | fiche courte d'un émetteur (Yahoo Finance) |
| `deals.py` | fiches des opérations CB (SEC et presse réunies) |
| `portfolio.py` | cours publiés pour l'onglet Portefeuille |
| `state.py` | ce qui a déjà été notifié |
| `notify.py` | messages ntfy |
| `brief.py` | assemblage du brief |
| `cli.py` | commandes `run` et `serve` |
