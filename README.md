# NOVA TECH

Boutique locale FastAPI / PostgreSQL : catalogue, compte, panier, portefeuille fictif, checkout et historique. Images et ressources locales ; aucun paiement bancaire.

## Démarrer

Ouvrir Docker Desktop, puis double-cliquer sur `Start.cmd`, ou exécuter :

```powershell
docker compose up --build -d --wait
```

Boutique : http://localhost:8000 · API : http://localhost:8000/docs

Le lanceur crée `.env` depuis `.env.example` si nécessaire. Manuellement : `Copy-Item .env.example .env` avant le premier démarrage. Compte fictif : `demo@novatech.local` / `NovaDemo2026!`. Chaque nouveau compte reçoit 25 000 DH fictifs.

La première construction nécessite Internet. Une fois les images préparées : `docker compose up -d --no-build --pull never`. PostgreSQL persiste dans le volume existant `racelab_postgres_data`. Le nom Compose et les migrations sont conservés pour préserver les données.

## Vérifier

Double-cliquer sur `Validate.cmd`, ou :

```powershell
docker compose --profile test run --rm --build tests
node tests/store-recovery.test.cjs
py scripts/check_static.py
```

Pytest utilise un schéma PostgreSQL isolé. Résultats : `test-results/junit.xml`. Les données de la boutique ne sont pas vidées par la suite.

## Logs, arrêt et réinitialisation

```powershell
docker compose logs --tail 100 web
docker compose stop
powershell -ExecutionPolicy Bypass -File .\scripts\Reset.ps1
```

La réinitialisation demande de taper RESET et supprime les données fictives du projet.

## Sécurité

Sessions HttpOnly, vérification d'origine, prix calculés au serveur, transactions PostgreSQL, verrous, versions du panier, paiement idempotent et snapshots de commandes immuables conservés. Montants en centimes entiers. Voir `SECURITY.md` et `DATABASE.md`.

## Copie locale pour la soutenance

La copie avec condition de concurrence est dans `docker-compose.lab.yml`. Elle a sa propre base PostgreSQL, son propre volume et son cookie de session. Elle répond seulement sur `127.0.0.1:8001` ; la boutique sécurisée reste sur le port 8000. Voir [LAB_GUIDE.md](LAB_GUIDE.md) pour la manipulation manuelle et les limites observables.
