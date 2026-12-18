# Dictionnaires du correcteur d'orthographe

`fr.json.gz`, `en.json.gz`, `de.json.gz` : listes de mots avec leur fréquence, reprises telles quelles de
pyspellchecker 0.9.1 (licence MIT, `LICENSE`, https://github.com/barrust/pyspellchecker). Lues par
`plume_core/spell.py`, sans la bibliothèque elle-même. Pour les mettre à jour : reprendre
`spellchecker/resources/<langue>.json.gz` d'une version plus récente.
