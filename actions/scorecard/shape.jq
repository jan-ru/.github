# Scorecard's raw JSON (--format=json) as jan-ru/control-tower ADR-0005's object: version and score as
# Scorecard reports them, and each decided check (an integer 0 to 10; -1 is undecided and left out).
# An overall score outside 0..10, or no version, gives nothing.
if (.score | type) == "number" and .score >= 0 and .score <= 10
   and (.scorecard.version | type) == "string" and (.scorecard.version | length) > 0
then {version: .scorecard.version, score: .score}
     + ([.checks[]? | select((.score | type) == "number" and .score >= 0 and .score <= 10 and .score == (.score | floor))
         | {key: .name, value: .score}]
        | if length > 0 then {checks: from_entries} else {} end)
else empty end
