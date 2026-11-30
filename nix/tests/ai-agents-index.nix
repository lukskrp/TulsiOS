# ADR 0023: every package the Software Center's AI Agents page offers is in the
# package index (a renamed attr fails here, not as a dead card), and each unfree
# one is on tulsi.daemon.unfreeAgents, so it can be installed once its licence
# is accepted. ADR 0034: the same for the Featured page (which offers no unfree
# software). ADR 0051: the same for the category pages.
{
  runCommand,
  jq,
  tulsi-package-index,
  unfreeAgents,
}:

runCommand "ai-agents-index"
  {
    nativeBuildInputs = [ jq ];
    agents = ../../apps/ocimum-software-center/ocimum_software_center/ai-agents.json;
    featured = ../../apps/ocimum-software-center/ocimum_software_center/featured.json;
    categories = ../../apps/ocimum-software-center/ocimum_software_center/categories.json;
    allowed = builtins.toJSON unfreeAgents;
  }
  ''
    jq -r '.agents[] | .attr, (.variants // {} | .[])' "$agents" | sort -u > wanted
    jq -r '.[][0]' ${tulsi-package-index} | sort -u > indexed
    missing=$(comm -23 wanted indexed)
    if [ -n "$missing" ]; then
      echo "not in the package index: $missing" >&2
      exit 1
    fi
    jq -r '.[] | select(.[4]) | .[0]' ${tulsi-package-index} | sort -u > unfree
    echo "$allowed" | jq -r '.[]' | sort -u > allowed
    blocked=$(comm -12 wanted unfree | comm -23 - allowed)
    if [ -n "$blocked" ]; then
      echo "unfree, but not in tulsi.daemon.unfreeAgents: $blocked" >&2
      exit 1
    fi
    jq -r '.sections[].apps[].attr' "$featured" | sort -u > featured
    missing=$(comm -23 featured indexed)
    if [ -n "$missing" ]; then
      echo "Featured, but not in the package index: $missing" >&2
      exit 1
    fi
    unfree_featured=$(comm -12 featured unfree)
    if [ -n "$unfree_featured" ]; then
      echo "Featured, but unfree: $unfree_featured" >&2
      exit 1
    fi
    # ADR 0051: the category pages, the same rules as Featured.
    jq -r '.categories[].apps[].attr' "$categories" | sort -u > categorized
    missing=$(comm -23 categorized indexed)
    if [ -n "$missing" ]; then
      echo "In a category, but not in the package index: $missing" >&2
      exit 1
    fi
    unfree_categorized=$(comm -12 categorized unfree)
    if [ -n "$unfree_categorized" ]; then
      echo "In a category, but unfree: $unfree_categorized" >&2
      exit 1
    fi
    echo "$(wc -l < wanted) AI packages, $(wc -l < featured) featured and $(wc -l < categorized) in categories, all in the index" > $out
  ''
