# Scribob

Une dictée vocale Windows locale, pensée pour une NVIDIA RTX 4070 SUPER.

## Fonctionnalités

1. Overlay discret pendant l'écoute et la transcription.
2. Indicateur d'état `PRÊT / ÉCOUTE / TRANSCRIPTION / ERREUR`.
3. Sons optionnels au début et à la fin de la capture.
4. Configuration graphique dans une interface Windows.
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

En mode **basculer** :
- appuyer = début
- rappuyer = fin

Le silence ne coupe jamais une capture.

## Configuration

L'icône de la zone de notification permet d'ouvrir **Paramètres**.

Paramètres disponibles :
- raccourci
- mode push-to-talk / bascule
- microphone
- langue
- modèle
- beam size
- prompt initial
- vocabulaire personnalisé : termes mal reconnus (marques, acronymes) et leurs alias, ex. `Adyen = ADN, adienne`. Le terme est suggéré à Whisper, et chaque alias trouvé dans la transcription est remplacé par le terme avant le post-traitement
- sons
- démarrage Windows
- ajout d'un espace avant le texte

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
