# Plume (bureau)

Plume pour Windows, macOS et Linux : courrier, agenda, contacts, notes, tâches, mots de passe, Ornis et Meet (discussions et
appels) du compte Orneos dans une seule app native, avec la Photothèque (ouverte depuis le panneau Apps, pas depuis le rail).
Le bouton Apps ouvre le même panneau que le site et le cloud ([design/apps/README.md](../design/apps/README.md)) : recherche,
apps épinglées du compte, familles ; les autres apps, marquées d'un petit nuage, s'ouvrent dans le navigateur, déjà connectées.
Le rail, lui, ne change jamais. Plume remplace l'ancien lanceur Electron.

La carte des lieux de la Photothèque demande QtLocation et son extension `geoservices` (tuiles OpenStreetMap) : `plume.spec`
les garde. Ses vidéos s'ouvrent dans le lecteur de l'ordinateur (QtMultimedia en QML n'est pas embarqué).

Meet démarre avec Plume (les appels sonnent fenêtre fermée) ; sa page d'appel (QtWebEngine) n'est chargée que pendant un appel.
QtWebSockets (signaling : sonnerie immédiate, « … écrit ») et QtMultimedia (messages vocaux) restent donc dans le paquet.
Sur macOS, la caméra et le micro sont demandés une fois (Meet, et la photo envoyée à Ornis ; `NSCameraUsageDescription`, `NSMicrophoneUsageDescription` de `plume.spec`). Avant chaque appel, `plume-media` (`plume/macos/media.swift`, à côté de Plume pour que macOS nomme Plume) les demande à macOS : la page de l'appel (QtWebEngine) ne le fait pas, et un micro refusé ou pas encore demandé lui donne du silence sans erreur. Chaque mise à jour (signature ad hoc) peut faire redemander. Sous Windows, `meet_core/micaccess.py` lit le réglage « Autoriser les applications de bureau à accéder à votre microphone » (Plume en est une, Teams non).

**Ce dossier ne contient que l'empaquetage.** Le code est celui des apps d'Orneos OS
(`os/files/usr/share/orneos*`). Toute amélioration d'un module profite donc aux deux. Ce qui dépend du système
(trousseau, notifications, liens, démarrage) passe par `orneos/system.py`.

Ouverture avec la session (hors Orneos OS) : Réglages › Démarrage, ou la même case dans le menu de l'icône de la zone
de notification (les deux restent d'accord, `plume.autostart`). `system.set_autostart` écrit la clé `Run` du registre
(Windows, retirée par la désinstallation), un LaunchAgent (macOS) ou un `.desktop` dans `~/.config/autostart` (Linux),
toujours avec `--background` (zone de notification seule). Au lancement, une entrée existante est réécrite : elle suit
Plume s'il a changé de place (nouvelle AppImage).

Sélecteurs de fichiers (Joindre, Importer, Enregistrer sous…) : ceux du système partout (`system.native_dialogs()`, appelé avant l'app par chaque programme). Windows et macOS les ont toujours ; sous Linux, Qt passe par le thème de son bureau (KDE, GTK), que l'AppImage et le `.deb` n'embarquent pas : il dessinait alors son propre sélecteur, à la racine du disque. Plume y choisit le portail (`QT_QPA_PLATFORMTHEME=xdgdesktopportal`, plugin embarqué : le sélecteur de KDE, GNOME…) quand le thème du bureau manque ; sans portail, Qt reprend le sien. Chaque sélecteur part d'un dossier (`QtCore.StandardPaths`, importé `as Std` : son `Settings` masquerait celui d'Ornis) : Téléchargements pour enregistrer, avec le nom du fichier ; le dossier personnel (Images pour une photo) pour joindre. Ne préremplis jamais `"file:///" + nom` : c'est la racine du disque.

Mots de passe hors d'Orneos OS : la clé de la copie chiffrée va dans le trousseau du système (Gestionnaire
d'identifiants, Trousseau macOS, Secret Service), et le verrou demande le mot de passe du compte Windows
(`LogonUser`, pas le code PIN) ou Mac (`dscl -authonly`), ou Windows Hello (PowerShell, `UserConsentVerifier`) ou Touch ID (`plume-touchid`, `plume/macos/touchid.swift`, compilé par la CI dans `Plume.app/Contents/MacOS`). Le Wi-Fi (NetworkManager) et la lecture d'un QR code
à l'écran (Spectacle) n'existent que sous Linux ; un lien `otpauth://` collé ou ouvert marche partout.

Sur Orneos OS, le même code donne trois apps : Courrier, Agenda et Contacts (`plume --edition=mail|calendar|contacts`,
commandes `orneos-mail`…). Le `.rpm` de Plume reste installable à côté : il vit dans `/usr/lib/orneos-plume` et apporte
seul `/usr/bin/plume`, `eu.orneos.plume.desktop` et son icône, que l'image n'a plus.

## Fichiers

| Fichier | Rôle |
|---|---|
| `stage.py` | Copie les apps comme dans `/usr/share` et génère `apps.json` et les icônes (`os/tools/apps.py`). Télécharge les polices d'`os/Containerfile` (mêmes sommes de contrôle) et crée l'icône `.png`/`.ico`/`.icns`. |
| `plume.spec` | PyInstaller : Python, Qt et les bibliothèques. Les apps restent des fichiers (`launch.py`), comme sur l'OS. Les modules Qt inutiles (3D, multimédia…) sont retirés. |
| `requirements*.txt` | Versions figées, alignées sur Orneos OS : Qt 6.11, icalendar 6, dateutil 2.9. |
| `windows/plume.iss` | Installeur Inno Setup par utilisateur (`%LOCALAPPDATA%\Programs\Plume`), sans demande d'administrateur. Déclare `mailto:`, `webcal:`, `.ics` et `orneos://`. ⚠️ Ne change jamais son `AppId`. |
| `linux/build.sh` | AppImage (qui s'ajoute elle-même au menu) et `.deb` (`/opt/plume`). |
| `linux/rpm.sh` | `.rpm` noarch : les sources sur le Qt de Fedora, dans `/usr/lib/orneos-plume`. |

**Journal et gels.** Lancé depuis le Finder ou le menu Démarrer, Plume écrit ce qu'il afficherait dans un fichier (`launch.py`) : `~/Library/Logs/Plume.log` sur Mac, `%LOCALAPPDATA%\Orneos\State\plume.log` sur Windows, `~/.local/state/orneos/plume.log` sous Linux, vidé au-delà de 1 Mo. Chaque lancement y écrit une ligne `plume <version> started <date>`. Si la fenêtre ne répond plus pendant 10 s, le garde (`plume.watch_window`) y écrit la pile Python de chaque fil, une fois par gel, depuis un fil qui n'a pas besoin du verrou de Python, donc même dans un interblocage. Il y ajoute, à 10 s puis à 40 s, la **trace du gel** (`orneos/freezetrail.py`) : ce qui a été compté depuis la dernière réponse de la fenêtre et ses 160 derniers pas. La liste des messages de Meet y note les lignes faites et défaites, sa hauteur, sa position, ses retours en bas et le modèle remis à zéro (`ChatPane.qml`, `meet.trace` / `meet.tally`), jamais le texte d'un message : une boucle de mise en page s'y lit (gels de la 1.35.0 du 18/12, que ni la pile Python ni Qt ne nommaient). Cause trouvée le 19/12 : une carte de webhook (longue description de commits) dont le texte ne passait à la ligne qu'une fois la mise en page faite ; la ligne de la liste changeait de hauteur de plusieurs centaines de pixels, la liste la défaisait puis la refaisait sans fin (Plume figé, aucun message). Les textes des cartes et des bulles ont depuis leur largeur dès leur création (`EmbedCard.qml`, `MessageRow.qml`). Deux autres boucles trouvées le 22/12 (« Note à soi-même ») : une largeur de texte non entière, arrondie par la mise en page (toujours `Math.ceil(implicitWidth)`), et un retour en bas en deux temps (`atEnd` de `ChatPane.qml` : un seul mouvement, d'après la dernière ligne) ; banc `noteprobe.py`, sans cloud (`offline.sh`). Bancs : `realprobe.py` rejoue une vraie conversation, avec l'accord de son propriétaire (copie `out/real-room.json` faite à la main et effacée après, jamais dans le dépôt) ; `shapeprobe.py`, la forme d'une conversation sans son texte ; `cardloop.py`, des cartes de webhook à toutes les largeurs ; `openloop.py`. À la fermeture, le moteur QML est détruit avant les objets qu'il lit : plus de milliers de « Cannot read property … of null » qui effaçaient le reste. Pour un gel, demandez ce fichier ; sur Mac, ajoutez-y un échantillon pris pendant le gel (Moniteur d'activité, Plume, « Échantillonner le processus »). Banc : `os/tests/plume/quittest.py`.

macOS : `Plume.app` vient de `plume.spec` (`Info.plist` : `mailto`, `webcal`, `orneos`, `.ics`). La CI le signe
« ad hoc » et le met dans un DMG.

## Construire

La CI (`plume/ci/plume.yml`) construit sur Ubuntu 22.04, Windows, macOS arm64 (Apple Silicon) et macOS x86_64 (Mac Intel, runner `macos-15-intel`). Elle ne tourne pas dans ce dépôt
privé, dont les minutes GitHub gratuites sont épuisées (macOS compte 10 fois), mais sur **github.com/Nalem14/plume**,
un dépôt **public** où les runners sont gratuits, macOS compris. Il ne contient que les fichiers lus par le build
(liste `PATHS` de `tools/plume-ci.sh`) et il est remplacé à chaque build. ⚠️ Tout ce qui y va devient public : jamais
de secret dans ces fichiers.
```sh
sh tools/plume-ci.sh plume-v1.0.1        # la version de plume_core/__init__.py ; prend l'étiquette locale, sinon HEAD
sh tools/plume-ci.sh plume-test-essai    # un essai de HEAD (fichiers commités seulement)
```

`plume-ci.sh` compile d'abord tous les écrans avec le Qt des Mac Intel (6.9.3, plus ancien que partout ailleurs) :
`sh os/tests/qt69/run.sh`, dix secondes. `public`, `long`… y sont des mots réservés : `objet["public"]`, jamais `objet.public`.
Ce banc a aussi le Python des paquets (3.12, alors qu'Orneos OS a 3.14) : une fonction plus récente y manque sans bruit
(24/12 : `imaplib` sans `idle()`, le courrier n'arrivait pas en direct et se reconnectait toutes les 5 s, depuis le 26/10).
Une suite complète sur ce Qt : `BENCH=orneos-qt69 sh os/tests/tasks/run.sh` (ou `notes`).

Chaque paquet passe `--self-test` : les vues des modules, Chromium (QtWebEngine), le trousseau et les polices.
Les fichiers vont ensuite dans une *release* brouillon.

En local, sous Linux, depuis la racine du dépôt :
```sh
python plume/stage.py build/stage
PLUME_STAGE=build/stage pyinstaller --distpath build/dist --workpath build/work plume/plume.spec
sh plume/linux/build.sh build/dist/Plume dist "$(cat build/stage/version)"
sh plume/linux/rpm.sh build/stage dist
build/dist/Plume/Plume --self-test=report.txt && cat report.txt
```

## Publier

Sur le serveur, la signature se fait là où vit la clé :
```sh
sh tools/plume-publish.sh plume-v1.0.1 --channel=unstable   # essai
sh tools/plume-publish.sh plume-v1.0.1                      # tout le monde
```
Le script télécharge la release brouillon, puis appelle `tools/client-release.php plume`. Chaque fichier va dans
`public_html/downloads/plume/` et est signé en Ed25519 avec `private/clients/plume-ed25519.key` (à garder dans les
sauvegardes). Le manifeste `private/clients/plume.json` est servi par `/updates/plume`.

## Mises à jour

`orneos/updater.py` vérifie au démarrage, toutes les 6 h, au retour au premier plan après 2 h sans vérification
(`checkIfStale`) et sur « Rechercher les mises à jour » (Réglages › Compte, `checkNow` : « Recherche en cours… », « Plume
est à jour », le téléchargement en %, ou l'échec). Il n'accepte qu'un fichier dont le SHA-256 et la signature
correspondent : les binaires ne sont pas signés par Apple ni par Microsoft, cette signature est la seule garantie.
**Une seule mise à jour, sans avoir à y penser** (24/12). La version téléchargée est gardée avec sa signature
(`updates/pending.json`, relue et revérifiée) et s'installe au premier de ces moments :
- au clic sur la pastille ;
- dans la zone de notification, après 10 min sans fenêtre ouverte et sans rien en cours (`away` dans `plume.py`,
  `Suite.busy` : appel, réponse d'Ornis, bot, Code, routine, commande, terminal ; `begun` dans `Main.qml` : formulaire
  ouvert), sans rien montrer, et Plume revient dans la zone de notification (`--background`, `/BACKGROUND`) ;
- à la fermeture de Plume ;
- au lancement, avant la fenêtre (`install_at_launch`, `update_first`) : c'est ce qui sert quand l'ordinateur a été éteint.
  Pas quand Plume est ouvert pour un lien ou un fichier.

Une version en attente n'arrête pas les vérifications : une plus récente la remplace sans toucher à la pastille. Juste
avant d'installer (clic, zone de notification, lancement), Plume redemande au site : si une version vient de sortir, c'est
elle qui s'installe, sauf si elle doit prendre plus de 25 s environ ou si le site ne répond pas en 5 s (celle déjà là
s'installe alors). Une version retirée du site ne s'installe plus. Une installation automatique qui échoue est tentée
deux fois, puis seule la pastille la propose. ⚠️ Au lancement, `QCoreApplication.quit()` ne fait rien (Qt n'est pas encore
dans `exec()`) : c'est la boucle d'`update_first` qui rend la main. Tests : `updatertest.py`, `updatestarttest.py`.

Une version prête s'annonce par une barre fine en haut de la fenêtre avec, à droite, la pastille verte « Mettre à
jour » qui pulse (`Main.qml`, `updatePill`). Au clic, les fenêtres de Plume disparaissent et `UpdateSplash.qml` (fenêtre
`updateSplash`, ciel « Nuit », logo dans un anneau qui tourne) dit « Mise à jour de Plume » puis « Plume redémarre… »
jusqu'à la fermeture ; un échec rouvre les fenêtres et la pastille. Selon le paquet :
- Windows, macOS et AppImage : Plume se remplace lui-même ; sous Windows, l'installeur
  montre sa fenêtre de progression (`/SILENT`) quand on l'a demandé, rien à la fermeture (`/VERYSILENT`), et jamais
  pendant l'arrêt de Windows. ⚠️ Il met l'ancienne version de côté (`_internal.old`, `Plume.exe.old`) et la remet si
  l'installation échoue : n'efface jamais `_internal` avant la copie (jusqu'à la 1.33.0, un fichier encore tenu laissait
  un Plume qui ne démarrait plus, « No module named 'ornis_local' »). `windows/updatetest.ps1` le vérifie à chaque build ;
- `.deb` et `.rpm` : le fichier est confié à l'installeur du système.

Une version n'est jamais remplacée par une plus ancienne. Pour revenir en arrière, il faut publier une version plus
récente.

Pour une nouvelle version, augmente `VERSION` dans `os/files/usr/share/orneos-plume/plume_core/__init__.py`, commite,
pose l'étiquette `plume-v<version>`, puis lance `sh tools/plume-ci.sh plume-v<version>`.

## « Quoi de neuf » au premier plan

La récupération (`GET …/news?confirm=1`) ne prend pas la fenêtre quotidienne commune au navigateur et à Plume : `claim()` la réserve (`PUT …/news/shown`) juste avant d’ouvrir la fenêtre, et seul le premier appareil qui l’ouvre vraiment la montre (avant le 09/11, la demander suffisait à la consommer : Plume ne la montrait jamais). Elle ne démarre que lorsque la fenêtre est visible, active et connectée. Le retour au premier plan retente la récupération (au plus une fois par minute), en plus du contrôle toutes les six heures. Un changement de compte efface les annonces en attente et invalide les réponses précédentes ; fermer l’ancienne fenêtre ne marque rien lu sur le nouveau compte. Les éditions Agenda et Contacts restent silencieuses.

Tests sans réseau : `os/tests/plume/newstest.py` et `newsuitest.py`, inclus dans `os/tests/plume/run.sh`. Ce correctif de sources nécessite une nouvelle distribution pour les Plume déjà installés.
