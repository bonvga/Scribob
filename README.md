# Scribob

Une dictée vocale Windows locale, pensée pour une NVIDIA RTX 4070 SUPER.

## Fonctionnalités

1. Pastille discrète en bas de l'écran pendant l'écoute (avec niveau du micro) et la transcription.
2. État visible d'un coup d'œil : icône de la zone de notification grisée en pause, point rouge pendant l'écoute.
3. Sons optionnels au début et à la fin de la capture.
4. Un seul panneau, ouvert d'un clic sur l'icône : historique, vocabulaire et réglages, en thème clair ou sombre selon Windows.
5. Démarrage automatique avec Windows.
6. Raccourci global configurable.
7. Sélection du microphone.
8. Réglages Whisper configurables.
9. Build `.exe` silencieux + mode push-to-talk et mode continu.

La transcription utilise `faster-whisper` + `large-v3-turbo`.
Par défaut : CUDA + float16 + français.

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

## Premier lancement

Le modèle est téléchargé une seule fois depuis Hugging Face.
Ensuite l'inférence est locale.

## Contrôles par défaut

`Ctrl+Espace` en mode **maintenir** :
- appuyer = début de capture
- relâcher = transcription + collage

En mode **mains libres** :
- appuyer = début
- rappuyer = fin

Le silence ne coupe jamais une capture.

## Configuration

Un clic (gauche ou droit) sur l'icône de la zone de notification ouvre le
panneau Scribob au-dessus de l'horloge. Il se referme dès qu'on clique
ailleurs, avec `Échap` ou d'un nouveau clic sur l'icône.

- **En-tête** : état courant et raccourci à utiliser.
- **Tuiles d'accès rapide** : un clic met la **dictée** en pause (les modèles
  sont alors libérés de la mémoire) ou active la **mise en forme IA** ; la tuile
  IA affiche le style choisi.
- **Historique** : les dernières dictées ; un clic copie le texte. `Détails`
  affiche le texte avant/après mise en forme IA et permet de le retraiter avec
  un autre style ou une consigne libre. `Tout effacer` demande confirmation.
- **Vocabulaire** : termes mal reconnus (marques, acronymes) et leurs variantes,
  ex. `Adyen` ← `ADN, adienne`. Le terme est suggéré à Whisper, et chaque
  variante trouvée dans la transcription est remplacée par le terme avant le
  post-traitement.
- **Réglages** : raccourci (capturé au clavier), mode maintenir / mains libres,
  microphone, langue, modèle Whisper, mise en forme IA (activation, style,
  téléchargement du modèle), indicateur à l'écran, sons, espace avant le texte,
  démarrage avec Windows, et en avancé beam size et prompt initial.

Les réglages sont enregistrés et appliqués immédiatement, sans redémarrage
(un changement de modèle Whisper le recharge en arrière-plan).
`Quitter Scribob` se trouve en bas du panneau.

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
```

Pour mettre à jour une installation existante, copier `Scribob.exe` et `_internal\` par-dessus, sans écraser `config.json`, `history.json` ni `models\`, pour conserver ses réglages, son historique et ses modèles.

Le build est conçu pour embarquer les DLL CUDA nécessaires et appliquer un runtime hook avant le chargement de CTranslate2.

## Important

Le code source et l'application sont locaux. Le seul trafic réseau prévu est le téléchargement initial du modèle Whisper.

Le projet n'est pas signé numériquement. Windows Defender/SmartScreen peut afficher un avertissement au premier lancement d'un exécutable construit localement.


## Dépannage

Si l'application ne démarre pas correctement, le fichier `Scribob.log`
est créé à côté de l'exécutable.

`diagnose.bat` affiche les versions Python/CTranslate2, les DLL CUDA trouvées
et les microphones détectés.

Pour une installation portable, garder `Scribob.exe` et `config.default.json`
dans le même dossier. Le premier lancement crée `config.json` (vos réglages,
non versionné) à partir de `config.default.json`, et peut télécharger le modèle.


## Pourquoi ce format ?

PyInstaller `--onefile` compresse les bibliothèques dans l'EXE puis les
décompresse dans un dossier temporaire au démarrage. Pour une application
avec Whisper + CUDA, cela produit un très gros EXE et ajoute un travail
d'extraction à chaque lancement.

`--onedir` conserve le même fonctionnement, mais avec les DLL et fichiers
support à l'extérieur de l'EXE. C'est le format portable retenu pour
Scribob.


## Licence

Scribob est distribué sous licence [Mozilla Public License 2.0](LICENSE.txt).
Les bibliothèques tierces (faster-whisper, llama-cpp-python, modèles Whisper
et Qwen, etc.) restent soumises à leurs propres licences.
