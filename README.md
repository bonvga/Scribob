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
10. Synthèse vocale française locale (Piper) : réécouter une dictée de l'historique.
11. Serveur Wyoming optionnel : Home Assistant utilise la reconnaissance vocale
    et la synthèse vocale de Scribob.

La transcription utilise `faster-whisper` + `large-v3-turbo`.
Par défaut : CUDA + float16 + français.
La synthèse vocale utilise [Piper](https://github.com/OHF-Voice/piper1-gpl), sur le CPU.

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
  affiche le texte avant/après mise en forme IA, permet de l'écouter (`Écouter`,
  un second clic arrête la lecture) et de le retraiter avec un autre style ou
  une consigne libre. `Tout effacer` demande confirmation.
- **Vocabulaire** : termes mal reconnus (marques, acronymes) et leurs variantes,
  ex. `Adyen` ← `ADN, adienne`. Le terme est suggéré à Whisper, et chaque
  variante trouvée dans la transcription est remplacée par le terme avant le
  post-traitement.
- **Réglages** : raccourci (capturé au clavier), mode maintenir / mains libres,
  microphone, langue, modèle Whisper, mise en forme IA (activation, style,
  téléchargement du modèle), synthèse vocale (voix, téléchargement, débit,
  essai), Home Assistant (serveur Wyoming, découverte automatique, port),
  indicateur à l'écran, sons, espace avant le texte, démarrage avec Windows,
  et en avancé beam size et prompt initial.

Les réglages sont enregistrés et appliqués immédiatement, sans redémarrage
(un changement de modèle Whisper le recharge en arrière-plan).
`Quitter Scribob` se trouve en bas du panneau.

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

## Important

Le code source et l'application sont locaux. Le trafic réseau prévu se limite
au téléchargement initial des modèles (Whisper, et à la demande le modèle de
mise en forme IA et les voix Piper).

Si le serveur Wyoming est activé, Scribob écoute en plus sur le réseau local
(port `10300` par défaut) et s'y annonce en mDNS. Le protocole Wyoming n'a pas
d'authentification : tout appareil du réseau local peut alors faire transcrire
de l'audio ou synthétiser du texte. Ne l'activer que sur un réseau de confiance.

Le projet n'est pas signé numériquement. Windows Defender/SmartScreen peut afficher un avertissement au premier lancement d'un exécutable construit localement.


## Dépannage

Si l'application ne démarre pas correctement, le fichier `Scribob.log`
est créé à côté de l'exécutable.

`diagnose.bat` affiche les versions Python/CTranslate2, les DLL CUDA trouvées
et les microphones détectés.

Pour une installation portable, garder `Scribob.exe` et `_internal\` dans le
même dossier. Le premier lancement crée `config.json` (vos réglages, non
versionné) à partir des réglages par défaut embarqués (`config.default.json`),
et peut télécharger le modèle.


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

Piper (`piper-tts`, qui embarque espeak-ng) est sous licence GPL-3.0-or-later.
Le code source de Scribob reste sous MPL 2.0, une licence compatible avec la
GPL ; mais l'exécutable construit par `build.ps1` inclut Piper, et sa
redistribution doit donc respecter la GPL-3.0 pour l'ensemble. Chaque voix
Piper a sa propre licence, indiquée sur sa fiche Hugging Face.
