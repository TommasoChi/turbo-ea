# Limitation des requêtes du backend

Turbo EA limite certaines requêtes API par IP. Conservez `RATELIMIT_ENABLED=true` tant qu’une politique externe ne protège pas tous les accès au backend. Le réglage agit sur tous les quotas SlowAPI intégrés, sans exception par IP ni mode par utilisateur.

## Où les requêtes sont comptées

```text
Browser  -> edge Nginx -> backend API -> SlowAPI on selected routes
MCP user -> edge Nginx -> MCP server -> backend API -> same route checks
```

Le serveur MCP appelle normalement le backend directement. Une passerelle API devant Nginx peut donc manquer ce second trajet. Un maillage de services doit également disposer d’une règle explicite pour reprendre ces contrôles.

Chaque processus backend compte en mémoire par clé client et chemin réel sans chaîne de requête. Un autre identifiant de ressource dans le chemin peut avoir son propre compteur. Les méthodes partageant chemin et limite peuvent partager le compteur. La première requête comptée ouvre une fenêtre d’une minute. Le redémarrage efface les compteurs. Les processus et réplicas ont des quotas séparés.

### Quelle adresse IP compte ?

- Par défaut, le backend utilise le voisin réseau direct. Avec `TRUST_PROXY_HEADERS=true` et une adresse valide différente dans `X-Real-IP`, la clé combine les deux adresses.
- Nginx fourni remplace `X-Real-IP`. Si un autre proxy le précède, limitez `NGINX_TRUSTED_PROXIES` aux adresses ou plages CIDR des proxys fiables. Vérifiez les adresses clientes dans le [journal d’audit](audit-log.md).
- Gardez le backend privé. En accès direct, `TRUST_PROXY_HEADERS=false` empêche les clients de choisir l’adresse transmise pour le comptage.

Deux employés derrière le même NAT peuvent partager dix demandes de connexion par minute. Après six et quatre demandes via les mêmes proxy et processus backend, la suivante dans cette fenêtre reçoit HTTP 429. Les réussites comptent aussi. Les appels MCP directs peuvent partager ainsi l’adresse du serveur MCP.

## Quotas intégrés

Les autres opérations n’héritent pas automatiquement d’un quota par défaut.

| Domaine | Requêtes par minute |
|---|---|
| Authentification | 5 par opération pour inscription, mot de passe oublié et réinitialisation. 10 pour la connexion. 20 pour le rappel SSO. |
| Diagrammes et portails publics | 20 par rappel SSO. Lectures du portail limitées à 240 pour les fiches, 60 pour le portefeuille ou la carte des processus et 120 pour un flux de processus. |
| Sessions MCP | 120 créations, 600 renouvellements et 60 révocations. Uniquement les opérations de session. |
| Automatisations | 60 pour modifier des règles, lever des suspensions et utiliser des modèles. 30 pour les exécutions, essais, paramètres et modifications des secrets de webhook. |
| Langues personnalisées | 30 pour le catalogue, 10 pour l’installation ou la traduction et 600 pour le paquet. |
| Extensions | 30 pour le catalogue communautaire et 10 par route d’installation. |
| Enquêtes | 60 pour les réponses et chaque aperçu de coûts ou de licences. |

Une fois le quota épuisé, le backend renvoie HTTP 429. Attendez la prochaine fenêtre sans compter sur l’en-tête `Retry-After`. Vérifiez si la réponse vient du backend ou d’un proxy externe avant de modifier la limite.

## Exemples de configuration

### Docker Compose

Pour une installation autonome, conservez la valeur par défaut dans le fichier `.env` du déploiement.

```dotenv
RATELIMIT_ENABLED=true
```

Après vérification de la couverture externe, déléguez le contrôle avec `RATELIMIT_ENABLED=false` et recréez le backend avec le nouvel environnement. Dans une copie de développement temporaire, exécutez `python dev/compose.py up` depuis cette copie. Redémarrer le conteneur ne suffit pas pour appliquer l’environnement Compose modifié.

### Helm

Pour déléguer à une passerelle ou à un maillage de services configuré, utilisez un booléen dans le fichier de valeurs [Kubernetes](kubernetes.md).

```yaml
backend:
  rateLimitEnabled: false
```

Supprimez les doublons de `RATELIMIT_ENABLED` dans `backend.extraEnv`. Appliquez les valeurs lors de la prochaine mise à niveau Helm. L’option équivalente est `--set backend.rateLimitEnabled=false`.

## Vérification et retour en arrière

1. En environnement isolé, vérifiez les différentes adresses clientes et listez les clients contournant le proxy frontal.
2. Avec les limites intégrées actives, vérifiez la règle externe depuis le navigateur et entre services, y compris connexion, récupération du mot de passe et sessions MCP. Utilisez des comptes de test et vérifiez l’origine des HTTP 429 dans les journaux.
3. Désactivez les quotas internes après ces vérifications et confirmez que la règle externe reste efficace. Si un chemin échappe au contrôle, rétablissez `true` et recréez ou redéployez le backend.

Le verrouillage des comptes après échec de connexion et la limite distincte des lots d’écriture des extensions (`EXTENSION_MAX_BATCHES_PER_MINUTE`) restent actifs. Le contrat OpenAPI publié mentionne les réponses HTTP 429 possibles dans les deux configurations.
