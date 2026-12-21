# cb-watch

Une web app pour iPhone, sobre, qui fait le point sur le marché chaque jour, avec un accent sur les obligations convertibles (CB) :

- **Alertes** : seulement ce qui mérite l'attention.
  - Un indice bouge de plus de 2 %, ou le VIX dépasse 25.
  - Le seuil de soft call d'une CB suivie est proche ou franchi.
  - La conversion contingente s'ouvre.
  - Un put, l'ouverture d'un call ou la maturité arrive dans moins de 90 jours.
  - Le sous-jacent bouge de plus de 5 %.
  - Une CB est chère ou bon marché contre le modèle.
- **Marchés** : une dizaine de lignes.
  - S&P 500, Nasdaq 100, Euro Stoxx 50, VIX, EUR/USD, Bitcoin, HYG.
  - Taux US 2 ans et 10 ans (courbe officielle du Trésor) et taux EUR 10 ans AAA (courbe BCE).
- **Mes CB** : pour chaque obligation de la bibliothèque `cbresearch`, le cours frais du sous-jacent, le prix modèle TF, la parité, la prime, le delta et la prochaine échéance contractuelle.
- **Veille CB** : les annonces de convertibles déposées à la SEC (8-K) ces trois derniers jours.
  - Émissions annoncées ou placées.
  - Remboursements anticipés.
  - Rachats et échanges.

  Les émetteurs suivis apparaissent en tête.

Les nouveautés importantes arrivent en **notification push** par l'app gratuite **ntfy**. Un **widget** d'écran d'accueil est possible avec l'app gratuite **Scriptable**. Il n'y a pas d'app native, donc aucun compte développeur Apple n'est nécessaire.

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

Si l'environnement est à recréer :

```bash
python3.14 -m venv .venv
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

## 5. Widget d'écran d'accueil (Scriptable)

1. Installe **Scriptable** (gratuit).
2. Crée un nouveau script et colles-y le contenu de `widget/cbwatch.js`.
3. Remplace `BRIEF_URL` par `https://<ton-compte>.github.io/cb-watch/data/brief.json`.
4. Sur l'écran d'accueil, appui long, **+**, Scriptable, taille moyenne, puis choisis le script.

Le widget affiche cinq marchés et l'alerte la plus importante. Un toucher ouvre l'app.

## Réglages (`config.toml`)

- `[[markets]]` : les lignes du tableau. Elles sont de trois sortes :
  - `yahoo`, avec un symbole Yahoo Finance ;
  - `ust`, avec un tenor de la courbe du Trésor (`"2 Yr"`, `"10 Yr"`…) ;
  - `ecb`, avec une maturité en années.
- `[[bonds]]` : les CB suivies, par identifiant de `library/terms` dans cbresearch.
  - `market_price` (facultatif) est le prix clean observé. Il active le verdict cher ou bon marché.
- `[alerts]` : les seuils.
- `[edgar]` : la fenêtre de recherche et le nombre maximal d'annonces.

## Limites

- Le **prix modèle** est indicatif. C'est le modèle TF (EDP de Crank–Nicolson), calculé sur une grille plus grossière que dans la GUI.
  - Seul le cours de l'action est rafraîchi. La volatilité, les taux et le spread de crédit viennent du **dernier snapshot** sauvegardé dans cbresearch.
  - Pour les mettre à jour, télécharge un nouveau snapshot dans la GUI cbresearch, puis pousse-le.
- Les données Yahoo Finance sont gratuites, sans garantie et parfois en retard.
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
| `edgar.py` | recherche plein texte EDGAR |
| `state.py` | ce qui a déjà été notifié |
| `notify.py` | messages ntfy |
| `brief.py` | assemblage du brief |
| `cli.py` | commandes `run` et `serve` |
