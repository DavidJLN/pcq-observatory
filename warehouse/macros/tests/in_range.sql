{#
  Test générique : la colonne reste dans [min_value, max_value] (bornes comprises).

  Un test générique dbt est une requête qui renvoie les lignes fautives : le test passe si
  elle n'en renvoie aucune. Une fois défini, il s'emploie dans les fichiers YAML comme les
  tests intégrés (`not_null`, `unique`), sur n'importe quelle colonne :

      data_tests:
        - in_range:
            arguments: {min_value: 0, max_value: 1}

  dbt Core n'en fournit pas (le paquet dbt_utils, oui) : quelques lignes évitent une
  dépendance de plus. Les valeurs nulles ne sont pas fautives ici (c'est le rôle de not_null).
#}
{% test in_range(model, column_name, min_value, max_value) %}

select {{ column_name }}
from {{ model }}
where {{ column_name }} < {{ min_value }} or {{ column_name }} > {{ max_value }}

{% endtest %}
