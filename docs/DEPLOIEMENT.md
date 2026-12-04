# Mise en ligne sur Streamlit Community Cloud

Il faut environ 15 minutes. Tous les services utilisés ont une offre gratuite, sauf l'API
Anthropic, payée à l'usage : de l'ordre de quelques centimes à quelques dizaines de
centimes par livrable, selon sa longueur.

## 1. Clé API Anthropic (analyse de fond)

1. Créez un compte sur <https://console.anthropic.com>.
2. Dans **Billing**, ajoutez un moyen de paiement ou des crédits, puis fixez une **limite de dépenses mensuelle** (par exemple 20 €).
3. Dans **API Keys**, cliquez sur *Create Key* et copiez la clé (`sk-ant-…`).

## 2. Base Qdrant Cloud (anciens livrables)

Streamlit Cloud efface les fichiers locaux à chaque redémarrage. La base doit donc être
hébergée ailleurs.

1. Créez un compte sur <https://cloud.qdrant.io>.
2. Cliquez sur **Create cluster**, choisissez **Free tier** et, de préférence, une région européenne.
3. Copiez l'**URL du cluster** (`https://….cloud.qdrant.io`) et créez une **API key**.

## 3. Déployer l'app

1. Allez sur <https://share.streamlit.io> et connectez-vous avec votre compte GitHub.
2. Cliquez sur **Create app**, puis **Deploy a public app from GitHub**, et renseignez :
   - Repository : `mmalaisse/ProjetIAlivrableassistant`
   - Branch : la branche qui contient le code (`main` après fusion)
   - Main file path : `app.py`
3. Ouvrez **Advanced settings**, puis **Secrets**, et collez le contenu suivant en le complétant :

   ```toml
   APP_PASSWORD = "mot-de-passe-partage-IJC"
   ADMIN_PASSWORD = "mot-de-passe-PM-Qualite"
   ANTHROPIC_API_KEY = "sk-ant-..."
   QDRANT_URL = "https://xxxx.cloud.qdrant.io"
   QDRANT_API_KEY = "..."
   ```

4. Cliquez sur **Deploy**. Le premier démarrage prend 2 à 4 minutes, le temps d'installer les dépendances et de télécharger le modèle d'embeddings.

> « Public app » signifie que l'URL est accessible à tous, mais l'app demande
> `APP_PASSWORD` avant toute utilisation. Ne laissez jamais `APP_PASSWORD` vide en
> ligne : votre clé API serait utilisable par n'importe qui.

## 4. Alimenter la base de références

Dans l'app, ouvrez la page **📚 Base de livrables**, saisissez le mot de passe admin,
puis déposez les anciens livrables **validés** en renseignant leur type, la mission et
l'année.

Pour un import en masse depuis votre ordinateur, avec les mêmes `QDRANT_URL` et
`QDRANT_API_KEY` dans `.streamlit/secrets.toml` :

```bash
python -m scripts.ingest "chemin/vers/livrables_valides" --type "Étude de marché" --year 2024
```

## 5. Partager

Envoyez l'URL de l'app (`https://<nom>.streamlit.app`) et le mot de passe partagé aux
consultants. Gardez le mot de passe admin pour les PM et le département Qualité.

## Dépannage

| Symptôme | Cause probable / solution |
|---|---|
| « Clé API Anthropic absente » | Le secret `ANTHROPIC_API_KEY` est mal nommé ou absent. Redémarrez l'app après modification. |
| « Correcteur orthographique indisponible » | Le quota de l'API publique LanguageTool est dépassé (20 requêtes par minute). Réessayez dans une minute. |
| « Base de livrables indisponible » | Vérifiez `QDRANT_URL` et `QDRANT_API_KEY`. Un cluster gratuit inactif plusieurs semaines peut être suspendu : réactivez-le depuis cloud.qdrant.io. |
| L'app redémarre pendant l'analyse | Le livrable est très volumineux et dépasse la mémoire de l'offre gratuite. Exportez une version sans annexes. |
