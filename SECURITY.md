# Sécurité NOVA TECH

- Mots de passe Argon2 ; sessions opaques expirant après huit heures, token conservé sous forme d'empreinte en base. Cookies HttpOnly et SameSite Strict.
- Contrôle Origin des écritures navigateur, hôtes autorisés et headers CSP/nosniff/anti-frame. Accès aux commandes et aux références de paiement limité au propriétaire.
- Prix et totaux calculés côté serveur, montants en centimes entiers. Aucun paiement bancaire réel.
- Checkout sous transaction PostgreSQL : portefeuille, panier, puis produits verrouillés par ID croissant. Vérification du solde, du stock et de la version du panier avant les écritures.
- Versions optimistes SQLAlchemy conservées. Contraintes SQL de stock et solde non négatifs, clés étrangères et unicité des références de paiement.
- Idempotence liée à l'utilisateur et à la version du panier ; une répétition retrouve la commande payée. La lecture `/api/payments/{idempotency_key}` permet de récupérer une confirmation après réponse perdue.
- Snapshots de commandes et paiements immuables ; contraintes différées vérifiant la cohérence des lignes, du total, du paiement et du propriétaire.
- Logs backend JSON et AuditLogs conservés : UUID de requête, événements, versions et horodatages UTC. Les secrets et cookies ne sont pas journalisés.
- Services exposés uniquement sur 127.0.0.1 par défaut ; PostgreSQL sans port publié. Le projet reste destiné à un usage local avec données et identifiants fictifs.

Les protections transactionnelles et les migrations existantes ne sont pas modifiées par la simplification de l'interface.