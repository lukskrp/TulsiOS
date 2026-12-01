# ADR 0023: every package the Software Center's AI Agents page offers is in the
# package index (a renamed attr fails here, not as a dead card), and each unfree
# one is on tulsi.daemon.unfreeAgents, so it can be installed once its licence
# is accepted. ADR 0034: the same for the Featured page (which offers no unfree
# software). ADR 0051: the same for the category pages. ADR 0053: a category app's
# graphics variants too. ADR 0054: the Unfree category holds only unfree software,
# each on tulsi.daemon.unfreeApps or unfreeAgents; every other category stays free.
{
  runCommand,
  jq,
  tulsi-package-index,
  unfreeAgents,
  unfreeApps,
}:

runCommand "ai-agents-index"
  {
    nativeBuildInputs = [ jq ];
    agents = ../../apps/ocimum-software-center/ocimum_software_center/ai-agents.json;
    featured = ../../apps/ocimum-software-center/ocimum_software_center/featured.json;
    categories = ../../apps/ocimum-software-center/ocimum_software_center/categories.json;
    equivalents = ../../apps/ocimum-software-center/ocimum_software_center/windows-equivalents.json;
    models = ../../apps/ocimum-software-center/ocimum_software_center/ai-models.json;
    allowed = builtins.toJSON (unfreeAgents ++ unfreeApps);
  }
  ''
    # ADR 0059: each catalogue says when it was last reviewed and how often it should be
    # (scripts/upkeep.sh reports the overdue ones; a build can't know today's date).
    for f in "$agents" "$models" "$featured" "$categories" "$equivalents"; do
      if ! jq -e '(.reviewed | type == "string" and test("^[0-9]{4}-[0-9]{2}-[0-9]{2}$"))
                  and (.review_every_days | type == "number" and . > 0)' "$f" > /dev/null; then
        echo "$(basename "$f"): needs \"reviewed\": \"YYYY-MM-DD\" and \"review_every_days\": N" >&2
        exit 1
      fi
    done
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
    # ADR 0051/0053: the category pages, with their graphics variants.
    attrs='.apps[] | .attr, (.variants // {} | .[])'
    jq -r ".categories[] | $attrs" "$categories" | sort -u > categorized
    missing=$(comm -23 categorized indexed)
    if [ -n "$missing" ]; then
      echo "In a category, but not in the package index: $missing" >&2
      exit 1
    fi
    # ADR 0054: free categories hold free software only ...
    jq -r ".categories[] | select(.unfree | not) | $attrs" "$categories" | sort -u > free_categorized
    unfree_categorized=$(comm -12 free_categorized unfree)
    if [ -n "$unfree_categorized" ]; then
      echo "In a free category, but unfree: $unfree_categorized" >&2
      exit 1
    fi
    # ... and the Unfree category only unfree software that can be installed.
    jq -r ".categories[] | select(.unfree) | $attrs" "$categories" | sort -u > in_unfree
    free_in_unfree=$(comm -23 in_unfree unfree)
    if [ -n "$free_in_unfree" ]; then
      echo "In the Unfree category, but free (put it in a free category): $free_in_unfree" >&2
      exit 1
    fi
    not_allowed=$(comm -23 in_unfree allowed)
    if [ -n "$not_allowed" ]; then
      echo "In the Unfree category, but not in tulsi.daemon.unfreeApps: $not_allowed" >&2
      exit 1
    fi
    # ADR 0058: the free equivalents of Windows programs search suggests.
    jq -r '.programs[].attrs[]' "$equivalents" | sort -u > equivalent
    missing=$(comm -23 equivalent indexed)
    if [ -n "$missing" ]; then
      echo "A Windows equivalent, but not in the package index: $missing" >&2
      exit 1
    fi
    unfree_equivalent=$(comm -12 equivalent unfree)
    if [ -n "$unfree_equivalent" ]; then
      echo "A Windows equivalent, but unfree: $unfree_equivalent" >&2
      exit 1
    fi
    echo "$(wc -l < wanted) AI packages, $(wc -l < featured) featured, $(wc -l < categorized) in categories ($(wc -l < in_unfree) unfree), $(wc -l < equivalent) Windows equivalents, all in the index" > $out
  ''
