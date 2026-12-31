# Base de données

Tous les prix et soldes sont des `BIGINT` en **centimes de DH**. 12 345 représente 123,45 DH. Les divisions et arrondis frontend servent uniquement à l'affichage ; aucune valeur calculée par le navigateur n'est acceptée comme total.

```mermaid
erDiagram
  users ||--|| carts : possede
  users ||--|| wallets : possede
  users ||--o{ auth_sessions : ouvre
  users ||--o{ orders : passe
  users ||--o{ audit_logs : genere
  categories ||--o{ products : contient
  carts ||--o{ cart_items : contient
  products ||--o{ cart_items : reference
  orders ||--|{ order_items : fige
  products ||--o{ order_items : reference
  orders ||--|| payments : reglee_par
  users ||--o{ payments : effectue
```

| Table | Champs / garanties principales |
|---|---|
| users | email unique normalisé, nom, hash Argon2, rôle |
| auth_sessions | empreinte de token opaque, utilisateur, expiration 8 h |
| categories | nom et slug uniques |
| products | SKU unique, stock ≥ 0, prix > 0, version > 0, specs JSON |
| carts | utilisateur unique, version optimiste |
| cart_items | couple panier/produit unique, quantité 1 à 99 |
| wallets | utilisateur unique, solde ≥ 0, version optimiste |
| orders | propriétaire, total > 0, statut payé, version panier, date |
| order_items | nom et prix figés, quantité, couple commande/produit unique |
| payments | commande unique, clé unique par utilisateur, montant > 0 |
| audit_logs | request ID, UTC, événement, source backend, détails JSON |

Les clés étrangères empêchent les références orphelines. Les suppressions de sessions suivent la suppression du compte ; les données financières ont des références restrictives. Il n'existe pas de suppression de compte ou de commande dans l'API.

## Migrations

`0001` crée explicitement tables et index (sans dépendre des modèles applicatifs courants). `0002` installe les protections financières :

- triggers `BEFORE UPDATE OR DELETE` sur commandes, lignes et paiements pour préserver les snapshots payés ;
- triggers de contrainte différés `AFTER INSERT`, contrôlés au commit : somme quantité × prix des lignes = total commande = paiement ; propriétaire et version du panier identiques entre paiement et commande.

Le trigger ne prétend pas reconstituer un grand livre bancaire. La correspondance entre débit portefeuille et paiement est assurée par le service unique sous transaction ; un rôle SQL disposant d'écritures arbitraires reste une frontière de confiance.

Commandes : `docker compose exec web alembic current` et `docker compose exec web alembic upgrade head`. Un downgrade est disponible pour développement, il détruit les données des tables retirées. La réinitialisation complète passe par le script explicitement confirmé.

READ COMMITTED est le niveau par défaut de PostgreSQL. Les `SELECT FOR UPDATE` des lignes critiques assurent la sérialisation utile au métier. Le compteur de version SQLAlchemy agit lors du flush ORM ; il ne protège pas les mises à jour SQL arbitraires. Les lectures de produits au catalogue ne réservent aucun stock.
