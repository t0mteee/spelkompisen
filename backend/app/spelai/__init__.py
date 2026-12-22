"""spel-ai-kompisen: FACITSIDAN (docs/spel-ai-kompisen-design.md, docs/spelai-facit.md).

Betrodd kod som fryser, validerar och rättar en AI-agents poolförslag mot
Spelkompisens egen standard. Agenten (sidoprojektet ~/spel-ai-kompisen) kan
läsa men aldrig ändra den här koden eller dess tabeller.

Tabellerna `spelai_*` skapas ENBART av scripts/migrera_spelai.py. Ingen kod här
skapar dem implicit; läsande vägar tål att de saknas.
"""

# PAUSAD 2026-12-22 (Samans beslut): agenten och dess roller gav för lite värde.
# De sex tjänsterna är stoppade (`tools/tjanster.sh stopp spelai-alla --permanent`).
# Flaggan gör att poolvarvet slutar samla agentens indata, att driftvakten inte
# larmar om stoppade jobb och att appen döljer beslutssidan. Starta igen: sätt
# True, byt `frysning.STANDARD_CONFIGS` till x5-nycklarna och kör
# `tools/tjanster.sh start spelai-alla`.
AKTIV = False
