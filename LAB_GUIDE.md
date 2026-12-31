# Copie NOVA TECH de soutenance

La copie utilise la même interface et le même catalogue que la boutique principale. Son service `labweb` possède un checkout volontairement non coordonné dans `app/lab_checkout.py`. Le service `labdb` possède une base et un volume distincts. Il n'y a aucun port PostgreSQL publié ; la page web n'écoute que sur `127.0.0.1:8001`. Un bandeau rouge identifie cette copie.

## Démarrage

Dans le dossier du projet, avec Docker Desktop actif :

```powershell
docker compose -f docker-compose.lab.yml up --build -d --wait
```

- Boutique sécurisée : http://localhost:8000 (si démarrée séparément avec `docker compose up -d`)
- Copie de soutenance : http://localhost:8001
- Compte fictif de la copie : `demo@novatech.local` / `NovaDemo2026!`

Les comptes et achats des deux boutiques sont indépendants. Les cookies ont des noms distincts. Ne pas exposer le port 8001 au réseau.

La page `/checkout` de la copie affiche la **version du panier** (l’instantané). Deux onglets de validation doivent montrer la même version pour tester la double validation. Toute modification du panier crée une nouvelle version et rend l’ancien onglet périmé.

## Démonstration 1 — double validation du même panier

1. Dans la copie sur le port **8001**, connectez-vous et ajoutez **un** Orbit Wireless au panier. Ouvre le panier à la version **N**, total **349,00 DH**.
2. Ouvrez `/checkout` dans **deux onglets** du même navigateur. Vérifiez que les deux pages affichent la même version et le même total. La copie prépare une référence de paiement neuve à chaque ouverture, même si l'onglet a été dupliqué.
3. **Ne modifiez plus le panier.** Cliquez « Confirmer et payer » dans le premier onglet, puis dans le second **avant la fin du délai** : **30 secondes** par défaut sur la copie (`LAB_CHECKOUT_DELAY` dans `docker-compose.lab.yml`).
4. Ouvrez `/orders` : deux commandes peuvent porter la même version initiale du panier. Le portefeuille et le stock sont débités deux fois. C'est l'effet réel du défaut de cohérence sur la copie.
5. Recommencez sur la boutique sécurisée du port **8000** avec un panier neuf : la seconde validation d'un panier périmé est refusée, ou la même référence renvoie la commande déjà créée.

## Démonstration 2 — course multi-endpoint (ajout pendant le paiement)

1. Préparez un panier avec **un** Orbit Wireless (**349,00 DH**) et ouvrez `/checkout`.
2. Cliquez « Confirmer et payer ». Le serveur valide le panier à **349,00 DH**, puis attend 30 secondes.
3. Pendant ces 30 secondes, dans un autre onglet, ouvrez `/catalog` et ajoutez un **NovaBook Pro 14** (**12 990,00 DH**). Le panier passe à une nouvelle version, avec un total de **13 339,00 DH**. Ne rechargez pas l'onglet de paiement déjà lancé.
4. À la fin du délai, la commande est construite avec le **panier frais** : Orbit Wireless + NovaBook Pro 14, total et paiement **13 339,00 DH**. Mais le portefeuille n'est débité que du montant validé au départ, soit **349,00 DH**. Le stock des deux produits est décrémenté.
5. Dans les logs ou `audit_logs`, l'événement `lab.checkout.used_stale_snapshot` montre `checked_total_cents: 34900`, `total_cents: 1333900`, `debited_cents: 34900` et `pricing_source: fresh_cart`.

L’effet inverse fonctionne aussi : ajouter une deuxième souris pendant la fenêtre donne 2 articles pour le prix validé d’un seul. Si vous retirez tous les articles pour annuler, la validation est annulée sans commande ni débit (sauf si un autre checkout a déjà vidé le même panier, cas de la démonstration 1). Si vous retirez seulement une partie du panier, la commande et le débit correspondent au panier restant.

Le résultat dépend du chevauchement temporel. Si l’action sur le panier arrive après la fenêtre, elle n’est pas prise en compte. Le backend ne force pas l’ouverture de deux requêtes : les actions sont manuelles. La faille illustrée est la **réutilisation d’un contrôle périmé** (même panier ou panier modifié) ; les contraintes SQL continuent d'interdire un stock ou un solde négatif.

## Pourquoi la copie échoue

La copie vérifie le panier, le stock et le solde dans une transaction de lecture, puis ferme celle-ci. Elle attend le délai configuré (30 secondes par défaut via `LAB_CHECKOUT_DELAY`, réglable entre 0 et 120 s). À l’écriture, elle relit le panier pour construire la commande et ses articles aux prix courants, mais calcule le débit du portefeuille avec le total validé avant l’attente (plafonné au total de la commande). Aucun verrou ni contrôle de version ne relie les deux moments : un ajout pendant l’attente est donc commandé sans être payé. Si le panier a été vidé par un autre checkout de la même version, le snapshot initial est réutilisé pour créer une seconde commande.

Le checkout sécurisé conserve une transaction et des verrous jusqu'au commit, puis vérifie la version du panier. Ces différences expliquent le résultat sans prétendre que le simulateur du navigateur constitue une preuve.

## Réinitialiser uniquement la copie

La commande ci-dessous supprime **uniquement** le volume et les données fictives de `nova_lab`. Elle ne touche pas au volume de la boutique principale :

```powershell
docker compose -f docker-compose.lab.yml down --volumes
docker compose -f docker-compose.lab.yml up --build -d --wait
```

Pour arrêter sans effacer les données : `docker compose -f docker-compose.lab.yml stop`.
