# fn.sh <addr>...: the guest code of functions
for f in "$@"; do F=$(grep -ln "DEFINE_REX_FUNC(sub_$f)" generated/default/*recomp.*.cpp); echo "== $f $(basename $F)"; awk -v n="DEFINE_REX_FUNC(sub_$f)" 'index($0,n){p=1} p{print} /^}/{if(p) exit}' $F | grep -E "^\s*// |^loc|^\s*[A-Z][A-Za-z0-9]*_84|^\s*if \([A-Z]" | sed 's/^\s*//; s|^// ||'; done
