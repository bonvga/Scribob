# Scribob

Dictée vocale locale pour Windows : on maintient un raccourci, on parle, et le
texte s'écrit dans l'application ouverte. La reconnaissance (Whisper) tourne
sur la carte graphique du PC. Une IA locale peut mettre le texte en forme, une
voix française peut le relire, et Home Assistant peut s'en servir pour son
assistant vocal. Aucun texte ni aucun son ne part sur Internet.

Pensée pour une NVIDIA RTX 4070 SUPER. Sans carte graphique compatible CUDA,
Whisper se rabat sur le processeur, plus lentement.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/panel-dark.png">
    <img src="docs/panel-light.png" width="440" alt="Le panneau Scribob ouvert sur l'onglet Réglages : état prêt, tuiles Dictée et Mise en forme IA, réglages du raccourci, du mode, du microphone et de la transcription">
  </picture>
</p>

## Fonctionnalités

### Dictée

- **Raccourci global**, `Ctrl+Espace` par défaut. Il fonctionne depuis
  n'importe quelle application ; pour le changer, on tape simplement la
  nouvelle combinaison dans les réglages.
- **Deux modes** : *maintenir* (on parle tant que le raccourci est enfoncé) ou
  *mains libres* (un appui pour démarrer, un second pour finir). Le silence ne
  coupe jamais une capture.
- **Collage automatique** dans l'application active. Le contenu du
  presse-papiers est restauré juste après. En option, un espace est ajouté
  avant le texte pour enchaîner plusieurs dictées dans une même phrase.
- **Choix du microphone**, ou celui par défaut de Windows.

### Reconnaissance vocale

- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) avec le modèle
  `large-v3-turbo`, en CUDA + float16. Quatre autres modèles au choix
  (`large-v3`, `medium`, `small`, `base`), rechargés en arrière-plan sans
  redémarrer.
- Français par défaut ; douze autres langues, ou détection automatique.
- **Vocabulaire personnalisé** pour les mots mal reconnus (marques, noms
  propres, acronymes) : le mot est suggéré à Whisper, et ses variantes
  entendues sont remplacées par lui, ex. `Adyen` ← `ADN, adienne`.
- Réglages avancés : beam size, et prompt initial pour orienter la
  ponctuation et le style.

### Mise en forme par IA (facultative)

- Un modèle local, [Qwen2.5 3B Instruct](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF)
  (≈ 2 Go, téléchargé depuis les réglages), retravaille chaque dictée avant
  qu'elle soit collée.
- Quatre styles : **résumé essentiel** (retire le blabla), **reformulation
  propre** (rien de supprimé), **compte-rendu structuré** et **traduction en
  anglais**.
- Le texte dicté est traité comme une donnée, jamais comme une consigne : une
  question dictée reste une question, sans réponse, et une instruction dictée
  n'est pas exécutée.
- Une dictée de l'historique peut être retraitée avec un autre style ou une
  consigne libre.

### Historique

- Les 10 dernières dictées ; un clic copie le texte.
- Le détail d'une dictée montre le texte avant et après mise en forme, et
  permet de le copier, de l'écouter ou de le retraiter.

### Synthèse vocale

- Cinq voix françaises [Piper](https://github.com/OHF-Voice/piper1-gpl)
  (Siwis, Jessica, Pierre, Tom, Gilles), téléchargées à la demande.
- Pour réécouter une dictée, à quatre débits, de lent à très rapide. Piper
  tourne sur le processeur et n'occupe pas la carte graphique.

### Home Assistant

- Serveur [Wyoming](https://github.com/OHF-Voice/wyoming) optionnel : Home
  Assistant utilise Whisper et Piper de Scribob pour son assistant vocal.
- Découverte automatique sur le réseau local (mDNS) ; un seul port pour les
  deux services.

### Intégration à Windows

- **Icône dans la zone de notification** : grisée en pause, avec un point
  rouge pendant l'écoute. Un clic ouvre le panneau, qui regroupe tout.
- **Pastille à l'écran** pendant l'écoute (avec le niveau du micro en
  direct), la transcription et la mise en forme. Elle ne prend jamais le
  focus : le texte arrive bien dans la bonne fenêtre.
- **Sons** au début et à la fin de l'écoute, et quand le texte est prêt ;
  chacun se désactive séparément.
- **Pause en un clic** : les modèles sont libérés de la mémoire et rechargés à
  la reprise.
- Thème clair ou sombre selon Windows, démarrage avec Windows, une seule
  instance à la fois.
- **Exécutable portable** : un dossier à copier, sans installation.

## Utilisation

### Premier lancement

Le modèle Whisper est téléchargé une seule fois depuis Hugging Face ; ensuite
tout tourne en local. Le modèle de mise en forme IA et les voix ne sont
téléchargés que si on les demande, depuis les réglages.

### Dicter

`Ctrl+Espace` en mode **maintenir** :
- appuyer = début de capture
- relâcher = transcription + collage

En mode **mains libres** :
- appuyer = début
- rappuyer = fin

Le silence ne coupe jamais une capture. Une capture est plafonnée à 3 minutes
d'audio.

### Le panneau

Un clic (gauche ou droit) sur l'icône de la zone de notification ouvre le
panneau Scribob au-dessus de l'horloge. Il se referme dès qu'on clique
ailleurs, avec `Échap` ou d'un nouveau clic sur l'icône. `Ctrl+1` à `Ctrl+3`
(ou `Ctrl+Tab`) passent d'un onglet à l'autre.

- **En-tête** : état courant et raccourci à utiliser.
- **Tuiles d'accès rapide** : un clic met la **dictée** en pause (les modèles
  sont alors libérés de la mémoire) ou active la **mise en forme IA** ; la tuile
  IA affiche le style choisi.
- **Historique** : les dernières dictées ; un clic copie le texte. `Détails`
  affiche le texte avant/après mise en forme IA, permet de l'écouter (`Écouter`,
  un second clic arrête la lecture) et de le retraiter avec un autre style ou
  une consigne libre. Le résultat d'un retraitement n'est pas collé : on le
  copie où l'on veut. `Tout effacer` demande confirmation.
- **Vocabulaire** : termes mal reconnus et leurs variantes. Le terme est
  suggéré à Whisper, et chaque variante trouvée dans la transcription est
  remplacée par le terme avant la mise en forme IA. Un terme sans variante aide
  seulement la reconnaissance. Éviter les variantes qui sont aussi des mots
  courants : elles seraient remplacées partout.
- **Réglages** : voir ci-dessous.

En bas du panneau : la version et `Quitter Scribob`.

### Réglages

| Section | Réglages |
| --- | --- |
| Dictée | raccourci (capturé au clavier), mode maintenir / mains libres, microphone |
| Transcription | langue parlée, modèle Whisper (avec son état : chargé, sur CUDA ou CPU) |
| Mise en forme par IA | activation, style, téléchargement du modèle |
| Synthèse vocale | voix, téléchargement, débit, essai de la voix |
| Home Assistant | serveur Wyoming, état de la connexion, découverte automatique, port |
| Pendant la dictée | indicateur à l'écran, son au début, à la fin, quand le texte est prêt |
| Général | espace avant le texte, démarrage avec Windows |
| Avancé | beam size, prompt initial |

Les réglages sont enregistrés et appliqués immédiatement, sans redémarrage
(un changement de modèle Whisper le recharge en arrière-plan).

<details>
<summary>Voir la page Réglages en entier</summary>
<br>
<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/settings-dark.png">
    <img src="docs/settings-light.png" width="440" alt="La page Réglages complète : Dictée, Transcription, Mise en forme par IA, Synthèse vocale, Home Assistant, Pendant la dictée, Général et Avancé">
  </picture>
</p>
</details>

#### Réglages accessibles uniquement dans `config.json`

`config.json` se trouve à côté de l'exécutable. Quitter Scribob avant de le
modifier : il n'est lu qu'au démarrage, et réécrit à chaque réglage changé
dans le panneau.

- `device` (`cuda` ou `cpu`) et `compute_type` (`float16`, `int8`…) : où et
  avec quelle précision tourne Whisper.
- `max_recording_seconds` : durée maximale d'une capture (180 par défaut).
- `postprocess_presets` : remplace la consigne d'un style de mise en forme
  (`resume`, `propre`, `compte_rendu`, `traduction_en`). Le texte fourni
  remplace toute la consigne, y compris le garde-fou contre les instructions
  dictées : le reprendre depuis `postprocessor.py` au besoin.

## Synthèse vocale

Les voix françaises de Piper sont téléchargées à la demande depuis
[rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices)
(60 à 80 Mo chacune) dans `models\piper\` : Siwis (recommandée), Jessica et
Pierre, Tom, Gilles. Piper tourne sur le CPU et n'occupe pas de mémoire vidéo ;
une phrase se génère en quelques dizaines de millisecondes une fois la voix
chargée.

## Home Assistant (Wyoming)

Scribob peut servir de moteur de reconnaissance vocale (Whisper, sur la carte
graphique du PC) et de synthèse vocale (Piper) pour l'assistant vocal de
Home Assistant, via le protocole [Wyoming](https://github.com/OHF-Voice/wyoming).

1. Dans **Réglages › Home Assistant**, activer **Serveur Wyoming**. Au premier
   démarrage, le pare-feu Windows demande d'autoriser Scribob sur le réseau
   privé : accepter.
2. Dans Home Assistant, **Paramètres › Appareils et services** : Scribob
   apparaît dans les appareils découverts (découverte automatique activée).
   Sinon, **Ajouter une intégration › Wyoming Protocol** avec l'hôte et le port
   affichés dans Scribob (port `10300` par défaut).
3. Dans **Paramètres › Assistants vocaux**, choisir *Scribob · Whisper* pour la
   reconnaissance vocale et *Scribob · Piper* pour la synthèse vocale.

Un seul port sert les deux services. Les requêtes de Home Assistant profitent
du vocabulaire personnalisé mais ne passent pas par la mise en forme IA.
Seules les voix déjà téléchargées sont proposées : après en avoir téléchargé
une nouvelle, recharger l'intégration Wyoming dans Home Assistant. Le serveur
reste actif quand la dictée est en pause ; les modèles libérés sont alors
rechargés à la première requête, qui prend quelques secondes de plus.

## Confidentialité et réseau

Le code source et l'application sont locaux. Le trafic réseau prévu se limite
au téléchargement initial des modèles (Whisper, et à la demande le modèle de
mise en forme IA et les voix Piper).

Si le serveur Wyoming est activé, Scribob écoute en plus sur le réseau local
(port `10300` par défaut) et s'y annonce en mDNS. Le protocole Wyoming n'a pas
d'authentification : tout appareil du réseau local peut alors faire transcrire
de l'audio ou synthétiser du texte. Ne l'activer que sur un réseau de confiance.

## Installation depuis le source

Python 3.12 64 bits est supporté.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Pas besoin d'activer le venv si PowerShell bloque `Activate.ps1`.

Activer le hook Git qui incrémente automatiquement le numéro de version
(fichier `VERSION`) à chaque commit :

```powershell
git config core.hooksPath githooks
```

### CUDA sous Windows

Les derniers CTranslate2/faster-whisper attendent CUDA 12 + cuDNN 9 pour le GPU.
Le fichier `requirements.txt` installe les runtimes nécessaires via pip.

## Créer l'exécutable

Si PowerShell refuse de lancer `build.ps1` (« l'exécution de scripts est désactivée sur ce système »), autoriser une fois les scripts locaux pour son compte :

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Puis :

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\build.ps1
```

Le résultat sera dans :

```text
dist\Scribob\Scribob.exe
dist\Scribob\_internal\
```

Le dossier ne contient que ces deux éléments. Les fichiers de l'utilisateur
(`config.json`, `history.json`, `Scribob.log`, `models\`) sont créés à côté de
l'exécutable au premier lancement.

Pour mettre à jour une installation existante, copier `Scribob.exe` et `_internal\` par-dessus, sans écraser `config.json`, `history.json` ni `models\`, pour conserver ses réglages, son historique et ses modèles. Les anciens `config.default.json`, `logo.png` et `icon_tk.ico` posés à côté de l'exécutable par les versions précédentes ne servent plus et peuvent être supprimés.

Ce qui est embarqué est décrit dans `Scribob.spec` : les DLL CUDA nécessaires,
un runtime hook appliqué avant le chargement de CTranslate2, et seulement les
données utiles (ni sources Python, ni en-têtes C, ni données Tcl/Tk ou espeak-ng
inutilisées).

Le projet n'est pas signé numériquement. Windows Defender/SmartScreen peut afficher un avertissement au premier lancement d'un exécutable construit localement.

### Pourquoi ce format ?

PyInstaller `--onefile` compresse les bibliothèques dans l'EXE puis les
décompresse dans un dossier temporaire au démarrage. Pour une application
avec Whisper + CUDA, cela produit un très gros EXE et ajoute un travail
d'extraction à chaque lancement.

`--onedir` conserve le même fonctionnement, mais avec les DLL et fichiers
support à l'extérieur de l'EXE. C'est le format portable retenu pour
Scribob.

## Dépannage

Si l'application ne démarre pas correctement, le fichier `Scribob.log`
est créé à côté de l'exécutable.

`diagnose.bat` affiche les versions Python/CTranslate2, les DLL CUDA trouvées
et les microphones détectés.

Le réglage **Modèle de reconnaissance** indique si Whisper tourne sur la carte
graphique (`CUDA`) ou s'est rabattu sur le processeur (`CPU`) ; la raison du
repli est notée dans `Scribob.log`.

Pour une installation portable, garder `Scribob.exe` et `_internal\` dans le
même dossier. Le premier lancement crée `config.json` (vos réglages, non
versionné) à partir des réglages par défaut embarqués (`config.default.json`),
et peut télécharger le modèle.

## Licence

Scribob est distribué sous licence [Mozilla Public License 2.0](LICENSE.txt).
Les bibliothèques tierces (faster-whisper, llama-cpp-python, modèles Whisper
et Qwen, etc.) restent soumises à leurs propres licences.

Piper (`piper-tts`, qui embarque espeak-ng) est sous licence GPL-3.0-or-later.
Le code source de Scribob reste sous MPL 2.0, une licence compatible avec la
GPL ; mais l'exécutable construit par `build.ps1` inclut Piper, et sa
redistribution doit donc respecter la GPL-3.0 pour l'ensemble. Chaque voix
Piper a sa propre licence, indiquée sur sa fiche Hugging Face.
