# Reglages des tests : poses AVANT l'import de l'application (elle lit l'environnement au demarrage).
# Les tests utilisent la copie exportee du champion (MODELE_SOURCE=dossier) : ils ne dependent pas
# du serveur MLflow. Prerequis : python api/exporter_modele.py (depuis la racine du projet).
import os

os.environ["API_KEY"] = "cle-de-test"                 # une cle de test, pas la vraie cle du .env
os.environ["LIMITE_PAR_MINUTE"] = "5"                 # petite limite pour tester le 429 rapidement
os.environ["MODELE_SOURCE"] = "dossier"
os.environ["ORIGINES_WEB"] = "http://localhost:8081"
