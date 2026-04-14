# Cadre de simulation énergétique modulaire

> Documentation destinée aux développeurs juniors souhaitant comprendre et étendre le framework.

---

## Table des matières

1. [Introduction](#1-introduction)
2. [Architecture des fichiers](#2-architecture-des-fichiers)
3. [Diagramme UML](#3-diagramme-uml)
4. [Flux d'exécution du moteur](#4-flux-dexécution-du-moteur)
5. [L'état partagé — SharedState](#5-létat-partagé--sharedstate)
6. [Cycle de vie d'un module](#6-cycle-de-vie-dun-module)
7. [Ajouter un nouveau module](#7-ajouter-un-nouveau-module)
8. [Données externes](#8-données-externes)

---

## 1. Introduction

Ce framework permet de simuler le comportement d'un système énergétique sur une période donnée (par exemple un mois, pas à pas toutes les **15 minutes**). Il est conçu de façon **modulaire** : chaque composant du système (panneau solaire, batterie, compteur, etc.) est représenté par un **module** indépendant.

Les modules communiquent entre eux via un **état partagé** (le `SharedState`), qui joue le rôle de bus de données central. Un **moteur** (`SimulationEngine`) orchestre l'ensemble : il charge les modules, avance le temps pas à pas, et enregistre les résultats dans un fichier CSV.

Le pas de temps est **fixé à 15 minutes** et n'est pas configurable dans le scénario. Si des données externes sont importées depuis un fichier, elles doivent être fournies à cette résolution.

Les modules sont **découverts automatiquement** depuis le dossier `modules/` au démarrage — il suffit d'y déposer un nouveau fichier Python pour que la classe soit disponible dans les scénarios.

L'objectif de ce document est de vous permettre de comprendre comment le framework fonctionne, et d'y ajouter vos propres modules.

---

## 2. Architecture des fichiers

```
modular_framework/
├── core/                    # Cœur du framework (ne pas modifier)
│   ├── engine.py            # Moteur principal — orchestre la simulation
│   ├── module.py            # Classe abstraite Module — interface à implémenter
│   ├── shared_state.py      # Bus de données central entre les modules
│   └── external_data.py     # Chargeur générique de données externes CSV
│
├── modules/                 # Modules de simulation (vos implémentations ici)
│   └── ...                  # Chaque fichier = un type de composant
│
├── fileio/                  # Utilitaires d'entrée / sortie
│   ├── config_loader.py     # Chargement des fichiers YAML
│   └── output_writer.py     # Écriture du CSV de résultats
│
├── data/                    # Données externes (séries temporelles CSV)
│   └── pvgis_data.csv       # Exemple : données météo PVGIS
│
├── scenarios/               # Configurations de scénarios
│   └── mon_scenario/
│       ├── mon_scenario.yaml  # Descripteur principal (nommé comme le dossier)
│       ├── module_a.yaml      # Config d'un module
│       └── outputs/           # Résultats générés
│
├── tests/                   # Tests automatisés
│   ├── test_engine.py
│   └── test_shared_state.py
│
├── utils/                   # Scripts d'analyse et de visualisation
│   ├── fetch_pvgis.py
│   ├── plot_output.py
│   └── ...
│
├── doc/                     # Documentation (ce fichier)
│   ├── framework.md
│   └── diagrams/
│
└── main.py                  # Point d'entrée de l'application
```

![Architecture des fichiers](diagrams/architecture.png)

### Rôles résumés

| Dossier / fichier | Rôle |
|---|---|
| `core/engine.py` | Lit le scénario YAML, découvre et charge les modules, exécute la boucle temporelle |
| `core/module.py` | Définit l'interface que tout module doit respecter |
| `core/shared_state.py` | Stocke et transmet les valeurs entre modules à chaque pas de temps |
| `core/external_data.py` | Chargeur générique de fichiers CSV externes vers le `SharedState` |
| `modules/` | Contient les implémentations concrètes des composants |
| `fileio/` | Charge les YAML et écrit le CSV de sortie |
| `data/` | Fichiers CSV de données externes (météo, tarifs, etc.) |
| `scenarios/` | Décrit quels modules utiliser, avec quels paramètres |
| `utils/` | Scripts utilitaires hors simulation (visualisation, téléchargement, analyse) |

### Structure d'un scénario

```yaml
simulation:
  start: "2023-01-01 00:00:00"   # début de la simulation (ISO, avec heure)
  end:   "2023-02-01 00:00:00"   # fin (exclusive)
  # pas de champ timestep — fixé à 15 min par le moteur

external_data:             # optionnel — omettez la section si non nécessaire
  - name: weather          # préfixe des clés SharedState (utilisé dans les logs)
    time_column: DateTime  # colonne du CSV utilisée comme index temporel
    file: pvgis_data.csv   # chemin relatif au dossier modular_framework/data/

pipeline:
  - name: simple_prod      # nom de l'instance (libre)
    module: SimpleProducer # nom de la classe Python dans modules/
    config: simple_producer.yaml

output:
  path: "outputs/resultat.csv"
```

> **Convention de nommage du fichier scénario** : le fichier YAML principal est nommé comme le dossier qui le contient (ex: `scenarios/on_grid_farm/on_grid_farm.yaml`).

---

## 3. Diagramme UML

Le diagramme ci-dessous montre les relations entre les grandes classes du framework.

![Diagramme UML](diagrams/uml_class.png)

**Points clés à retenir :**

- `Module` est une **classe abstraite** : elle définit l'interface que tous les modules doivent respecter, mais n'implémente pas la logique métier.
- `SimulationEngine` est le chef d'orchestre : il crée le `SharedState`, instancie les modules, et appelle leurs méthodes dans le bon ordre.
- `SharedState` est le seul canal de communication entre les modules — ils ne se connaissent pas directement.
- `ExternalDataLoader`, `ConfigLoader` et `OutputWriter` sont des utilitaires utilisés par le moteur.

---

## 4. Flux d'exécution du moteur

Quand on lance `main.py`, voici ce qui se passe dans `SimulationEngine.run()` :

![Flux d'exécution](diagrams/engine_flow.png)

1. **Charger le fichier scénario** — Le moteur lit le fichier YAML principal (nommé comme le dossier du scénario, ex: `on_grid_farm/on_grid_farm.yaml`) pour connaître la période de simulation, les modules à utiliser, et où écrire les résultats.

2. **Construire l'index temporel à 15 min (fixe)** — Un tableau de timestamps est créé à résolution fixe de 15 minutes (par exemple, du 1er janvier au 31 janvier = 2 976 pas de temps). Ce pas de temps n'est pas configurable.

3. **Créer le `SharedState`** — Le bus de données est instancié, vide pour l'instant.

4. **Charger les données externes (si présentes)** — Si la section `external_data:` est présente dans le scénario, chaque entrée est chargée dans le `SharedState` avant la boucle. Par exemple, un fournisseur météo génère les séries temporelles d'irradiance, température et vent. Cette section est entièrement optionnelle.

5. **Découvrir et initialiser les modules** — Le moteur scanne automatiquement le dossier `modules/` à la recherche de toutes les sous-classes de `Module`. Chaque module listé dans `pipeline:` est instancié et sa méthode `initialize()` est appelée. C'est là que les modules déclarent les variables qu'ils vont lire ou écrire.

6. **Afficher le rapport de dépendances** — Le moteur affiche quelles variables sont écrites par qui, et lues par qui. Utile pour déboguer.

7. **Boucle de simulation** — Pour chaque pas de temps `t`, le moteur appelle `step(t, state)` sur chaque module dans l'ordre du pipeline. Après chaque pas, un snapshot de toutes les valeurs est enregistré.

8. **Finalisation** — `finalize()` est appelé sur chaque module pour qu'il puisse calculer des statistiques cumulées.

9. **Écriture CSV** — Tous les snapshots sont assemblés en un `DataFrame` pandas et sauvegardés.

---

## 5. L'état partagé — SharedState

Le `SharedState` est le **seul moyen pour les modules d'échanger des données**. Chaque module lit et écrit dans ce bus central ; ils ne s'appellent jamais directement.

### Deux types de données

| Type | Description | Comment y accéder |
|---|---|---|
| **Scalaire** | Une valeur numérique pour le pas de temps courant (ex: puissance produite) | `state.get("nom.variable")` / `state.set("nom.variable", val)` |
| **Série temporelle (valeur)** | Une valeur issue d'une série pré-chargée, au pas de temps `t` | `state.get_at("weather.GHI", t)` |
| **Série temporelle (complète)** | La `pd.Series` ou le `DataFrame` entier pré-chargé avant la boucle | `state.get_timeseries("weather")` |

### Convention de nommage

Pour éviter les conflits entre modules, chaque variable doit être préfixée par le nom de l'instance du module :

```python
# Dans le module, self.name vaut "pv_central" (défini dans scenario.yaml)
state.set(f"{self.name}.power_kw", 12.5)
# → crée la variable "pv_central.power_kw" dans le SharedState
```

### Déclarer les variables

Dans `initialize()`, chaque module doit déclarer ses intentions :

```python
# Ce module va écrire cette variable à chaque pas de temps
state.declare_write(
    f"{self.name}.power_kw",
    unit="kW",
    description="Puissance produite par le panneau",
    owner=self.name,
)

# Ce module va lire cette variable (écrite par un autre module)
state.declare_read("weather.ghi", reader=self.name)
```

Ces déclarations servent uniquement à la **documentation et au rapport de dépendances** — le moteur ne les utilise pas pour contrôler les accès.

### Ordre du pipeline = ordre de dépendance

Le `SharedState` ne contient qu'une valeur scalaire à la fois par variable. Si le module A écrit `bus.net_kw` et que le module B doit le lire, **A doit apparaître avant B** dans `scenario.yaml`. Le moteur appelle `step()` dans l'ordre du pipeline, sans exception.

### Inclure une série temporelle dans l'historique (CSV)

Par défaut, seuls les **scalaires** (valeurs écrites via `state.set(...)`) apparaissent dans le CSV de sortie. Pour qu'une colonne de données externes y figure également, il faut la **marquer comme suivie** dans `initialize()` :

```python
def initialize(self, config, state, time_index):
    # La colonne "weather.GHI" sera échantillonnée à chaque pas de temps
    # et apparaîtra dans le CSV de sortie.
    state.track_timeseries("weather.GHI")
```

La méthode `track_timeseries()` doit être appelée **après** que la série a été chargée dans le `SharedState` (c'est-à-dire après la section `external_data:` du scénario). Elle lève une `KeyError` si la clé n'existe pas encore.

### Snapshot

À la fin de chaque pas de temps, le moteur appelle `state.snapshot(t)` qui retourne une copie de tous les scalaires courants **ainsi que les valeurs au temps `t` de toutes les séries marquées via `track_timeseries()`**. C'est cet historique de snapshots qui constitue le CSV final.

---

## 6. Cycle de vie d'un module

Chaque module passe par trois phases durant la simulation :

![Cycle de vie d'un module](diagrams/module_lifecycle.png)

### Phase 1 — `initialize(config, state, time_index)`

Appelée **une seule fois** avant le début de la boucle. C'est ici que le module :

- Déclare les variables qu'il va écrire (`state.declare_write(...)`)
- Déclare les variables qu'il va lire (`state.declare_read(...)`)
- Lit sa configuration (`config["ma_cle"]`)
- Précalcule les valeurs invariantes (durée d'un pas de temps, constantes, etc.)
- Charge d'éventuels fichiers auxiliaires (courbes de charge CSV, tables de lookup, etc.)

### Phase 2 — `step(t, state)`

Appelée **à chaque pas de temps**, dans l'ordre du pipeline. C'est la logique principale du module :

- Lire les valeurs dont il a besoin depuis `state`
- Effectuer le calcul
- Écrire le résultat dans `state`

```python
def step(self, t, state):
    ghi = state.get_at("weather.ghi", t)   # série temporelle
    net = state.get("bus.net_kw")           # scalaire d'un autre module
    puissance = ghi * self.area * self.efficiency / 1000
    state.set(f"{self.name}.power_kw", puissance)
```

### Phase 3 — `finalize(state)` *(optionnel)*

Appelée **une seule fois** après la fin de la boucle. Utile pour :

- Afficher un bilan (énergie totale, coût, etc.)
- Calculer des indicateurs agrégés
- Libérer des ressources

Cette méthode n'est pas abstraite — sa version par défaut ne fait rien, vous n'avez pas à l'implémenter si elle n'est pas nécessaire.

---

## 7. Ajouter un nouveau module

Voici le processus complet pour créer un nouveau module, illustré avec un exemple fictif : un générateur éolien (`WindTurbine`).

### Étape 1 — Créer le fichier du module

Créez `modules/wind_turbine.py` et héritez de `Module` :

```python
from core.module import Module


class WindTurbine(Module):
    """Génère de la puissance à partir de la vitesse du vent."""

    def initialize(self, config, state, time_index):
        # Déclarer la variable que ce module va écrire
        state.declare_write(
            f"{self.name}.power_kw",
            unit="kW",
            description="Puissance produite par l'éolienne",
            owner=self.name,
        )
        # Déclarer la variable que ce module va lire
        state.declare_read("weather.wind_speed_ms", reader=self.name)

        # Lire les paramètres de configuration
        self.rated_power_kw = config["rated_power_kw"]
        self.cut_in_ms = config.get("cut_in_ms", 3.0)   # vitesse minimale
        self.rated_ms = config.get("rated_ms", 12.0)    # vitesse nominale

    def step(self, t, state):
        wind = state.get_at("weather.wind_speed_ms", t)

        if wind < self.cut_in_ms:
            power = 0.0
        elif wind >= self.rated_ms:
            power = self.rated_power_kw
        else:
            # Interpolation linéaire entre cut-in et nominal
            ratio = (wind - self.cut_in_ms) / (self.rated_ms - self.cut_in_ms)
            power = ratio * self.rated_power_kw

        state.set(f"{self.name}.power_kw", power)

    def finalize(self, state):
        # optionnel — pas obligatoire d'implémenter cette méthode
        pass
```

### Étape 2 — Créer le fichier de configuration YAML

Créez `scenarios/mon_scenario/wind.yaml` avec les paramètres de votre module :

```yaml
rated_power_kw: 50.0
cut_in_ms: 3.0
rated_ms: 12.0
```

### Étape 3 — Ajouter le module au pipeline du scénario

Éditez `scenarios/mon_scenario/scenario.yaml` et ajoutez votre module dans `pipeline:` **à la bonne position** (avant tout module qui lirait ses sorties) :

```yaml
pipeline:
  - name: pv_central
    module: SolarProducer
    config: solar.yaml

  - name: eolienne_nord       # nom de l'instance (libre)
    module: WindTurbine       # nom de la classe Python dans modules/
    config: wind.yaml         # fichier de config créé à l'étape 2

  - name: farm_load
    module: SimpleConsumer
    config: consumer.yaml

  - name: ems
    module: EnergyManagementSystem
    config: ems.yaml

  # ...
```

### Étape 4 — Vérifier

Lancez la simulation :

```bash
cd modular_framework/
python main.py
```

Le moteur affichera le rapport de dépendances au démarrage. Vérifiez que votre variable `eolienne_nord.power_kw` y apparaît avec le bon propriétaire et les bons lecteurs.

Le CSV de sortie contiendra automatiquement une colonne `eolienne_nord.power_kw` pour chaque pas de temps.

> **Découverte automatique** : il n'y a aucune liste à maintenir manuellement. Le moteur scanne `modules/` au démarrage et enregistre toutes les sous-classes de `Module` qu'il y trouve. Déposer `wind_turbine.py` suffit.

### Récapitulatif

| Fichier | Action |
|---|---|
| `modules/wind_turbine.py` | Créer — implémenter `initialize()` et `step()` |
| `scenarios/mon_scenario/wind.yaml` | Créer — paramètres du module |
| `scenarios/mon_scenario/scenario.yaml` | Modifier — ajouter dans `pipeline:` |

---

## 8. Données externes

Les données externes sont des séries temporelles pré-chargées dans le `SharedState` **avant** la boucle de simulation. Les modules peuvent ensuite y accéder via `state.get_at(name, t)` à chaque pas de temps.

Le chargeur générique (`core/external_data.py`) accepte n'importe quel fichier CSV disposant d'une colonne temporelle, sans configuration supplémentaire.

### Déclarer des données externes dans un scénario

La section `external_data:` est **optionnelle**. Si elle est absente, aucune donnée externe n'est chargée.

```yaml
external_data:
  - name: weather          # préfixe des clés SharedState (utilisé dans les logs)
    time_column: DateTime  # colonne du CSV utilisée comme index temporel
    file: pvgis_data.csv   # chemin relatif à modular_framework/data/
```

Plusieurs sources peuvent coexister :

```yaml
external_data:
  - name: weather
    time_column: DateTime
    file: pvgis_data.csv
  - name: tarifs
    time_column: Timestamp
    file: tarifs_reseau.csv
```

### Nommage des variables dans le SharedState

Chaque colonne du CSV (hors colonne temporelle) est enregistrée sous la clé `<name>.<colonne>`, en conservant exactement la casse du nom de colonne.

Exemple — CSV avec colonnes `GHI`, `T2m`, `WS10m` et `name: weather` :

| Clé SharedState | Accès depuis un module |
|---|---|
| `weather.GHI` | `state.get_at("weather.GHI", t)` — valeur scalaire au pas `t` |
| `weather.T2m` | `state.get_at("weather.T2m", t)` |
| `weather.WS10m` | `state.get_at("weather.WS10m", t)` |
| `weather` | `state.get_timeseries("weather")` — DataFrame complet (toutes colonnes) |

Le chargeur enregistre également le **DataFrame complet** sous la clé bare `weather` (sans suffixe de colonne). Cela permet à des modules comme `PV` (qui utilisent pvlib) d'obtenir l'ensemble des colonnes météo en une seule fois dans `initialize()`, plutôt que de les lire colonne par colonne à chaque pas de temps.

### Inclure des colonnes externes dans le CSV de sortie

Pour qu'une colonne de données externes apparaisse dans le CSV final, appelez `track_timeseries()` dans `initialize()` :

```python
def initialize(self, config, state, time_index):
    state.track_timeseries("weather.GHI")   # ajouté au CSV à chaque pas de temps
    state.track_timeseries("weather.T2m")
```

Voir la section [5 — Inclure une série temporelle dans l'historique](#inclure-une-série-temporelle-dans-lhistorique-csv) pour le détail.

### Validations avant simulation

Le chargeur vérifie deux conditions avant que la boucle ne démarre, et lève une `ValueError` descriptive en cas d'échec :

1. **Pas de temps** — tous les intervalles du fichier doivent être exactement de **15 minutes**.
2. **Couverture** — le fichier doit couvrir l'intégralité de la période de simulation. Tout pas de temps manquant est signalé avec les horodatages du premier et du dernier manquant.
