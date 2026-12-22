# Périmètre vérifié du simulateur

Le contrôle porte sur les huit modules du schéma et les sections accessibles du cahier des charges initial. Le texte disponible s'interrompt dans la section 19. Les exemples de missions professionnelles des sections 1 à 4 servent de contexte. Le critère de démonstration est la possibilité de conduire une séance de la valorisation à l'explication du résultat, sans modifier le code.

| Section | Fonction démontrée | Limite de la version évaluée |
|---|---|---|
| 5. Transactions | Identifiant unique, horodatage, opérateur, book, contrepartie, filtres et export CSV. Les transactions opposées réduisent, soldent ou inversent la position. Suivi du prix moyen, du réalisé, du latent et des marges. | Pas d'import générique de transactions ni de journal persistant des corrections et annulations. |
| 6. Marché | Lecture CSV, contrôles de fraîcheur et de cohérence, rejeu chronologique de huit observations de XYZ. | Séance synthétique unique, taux et dividende constants. Flux externe et historique annuel absents. |
| 7. Valorisation | Calls et puts européens, futures, cinq sensibilités, volatilité implicite et contrôles numériques. Les stratégies simples se construisent jambe par jambe. | Pas de gestion dédiée des stratégies, d'options américaines ou exotiques, ni de calibration de modèles avancés. |
| 8. Résultat | Variation de NAV, impact des transactions et des frais, attribution delta, gamma, vega, theta, rho, résidu et rapprochement comptable. | Pas de ventilation par échéance, de vanna, de volga ni de financement détaillé. |
| 9. Risque | Sensibilités agrégées, consommation des limites, alerte à 80 %, quatre chocs combinés de spot et de volatilité avec revalorisation complète. | Pas de choc de courbe ou de déformation du sourire, ni de ventilation complète des concentrations. |
| 10. Couverture | Recherche entière de −60 à +60 futures, coûts, limites et plafond de position. Étude séparée de la couverture en actions par bandes et fréquence. | Un seul future dans la séance. Pas d'optimisation simultanée du gamma et du vega avec des options, ni de profondeur de carnet. |
| 11. Cotation | Six demandes, fourchette ajustée à la taille et à l'inventaire, arrondi, prime, marge théorique, coût, risques avant et après couverture, motif de blocage. | Réponse du client simulée. La marge théorique ne prédit pas le gain final. |
| 12. Volatilité | Grille de cinq strikes et trois maturités, interpolation et contrôles aux nœuds, comparaison calendaire à strike fixe. | Ces contrôles ne prouvent pas l'absence globale d'arbitrage. Pas de calibration historique, de vue 3D interactive ni de vega par zone. |
| 13. Briefing | Les chiffres de séance sont consultables dans l'interface. | Briefing automatique et assistant linguistique optionnels absents. |
| 14. Interface | Écran HTML autonome, décision par demande, déroulement automatique, retour, réinitialisation et export des lignes visibles. | Parcours précalculés, sans saisie libre de nouvelles demandes ni serveur d'exécution. |
| 15–16. Architecture et qualité | Python 3.12, modules métier, fichiers CSV, tests unitaires et d'intégration, automatisation GitHub. | Pas de base de données, d'API, de conteneur ni de journalisation durable. |
| 17. Démonstration | Ouverture, mouvements du marché, cotation, décision, couverture, limites et clôture. À 13 h 30, la demande bloquée laisse possible un ajustement du risque existant. | Book initial vide. L'acceptation et la couverture sont couplées. Le dimensionnement indicatif sur indice avec portefeuille initial et 252 séances reste une extension. |
| 18. Mesures | Temps de calcul, réduction du risque, frais, résidu et rapprochement reproductibles avec `python -m examples.audit`. | Les temps dépendent de la machine. Un jour de marché ne permet aucune conclusion statistique sur la performance. |
| 19. Organisation | Code, tests et démonstration locale disponibles. | Vidéo et déploiement externe non réalisés. Fin de section inaccessible. |

## Expérience de contrôle

Lancer les [vérifications](VALIDATION.md) puis ouvrir [la séance](output/desk.html). À 9 h 30, comparer les colonnes avant transaction, après transaction et après couverture. Les 27 futures ramènent le delta monétaire de −27 117,26 à +426,97 EUR. Le pire choc passe de −2 433,98 à −1 056,77 EUR avant frais. Le gamma et le vega demeurent inchangés par cette couverture linéaire.

En mode automatique, cinq transactions client et six couvertures coûtent 25 EUR de frais de couverture. La NAV atteint 99 468,67 EUR pour un capital initial de 100 000 EUR. Refuser uniquement la première demande puis terminer en automatique donne +12,94 EUR. Refuser toutes les demandes conserve le capital initial.

Les six décisions binaires donnent 64 chemins sur les mêmes prix. Les blocages ramènent ce nombre à 31 historiques distincts. L'écart comptable maximal est inférieur à 0,000000001 EUR. Le résidu de Taylor atteint pourtant 57,33 EUR à 15 h. Le premier chiffre vérifie les flux et les valorisations, le second mesure l'erreur d'une approximation locale.
