// Kort guide till byggaren (poolmodell x5). Beskriver bara det som går att välja.
export function BuilderGuide() {
  return <details className="builder-guide">
    <summary>Så väljs raderna</summary>
    <p>Byggaren prövar alla möjliga rader. En rad är bra när den har god chans att gå in
      och få väntas dela potten.</p>
    <p><b>Standard</b> gav bäst återbetalning i provet på gamla omgångar. <b>Säkrare</b> går
      in oftare men betalar mindre och ger lite sämre på sikt. <b>Större vinst</b> finns på
      13 matcher: den tar fler rader som få andra har, så 13 rätt kommer mer sällan men
      betalar mer.</p>
    <p>På 13 matcher är <b>spridda rader</b> utgångsläget: två rader skiljer sig alltid i
      minst tre matcher, så kupongen klarar att några favoriter missar. Du får oftare 10, 11
      och 12 rätt men mer sällan 13. <b>Täta rader</b> gör tvärtom och lägger ofta samma
      tecken på nästan alla rader i fyra matcher.</p>
    <p>Topptipset betalar bara för 8 rätt, så där hjälper det inte att sprida raderna.
      <b> Värderader</b> är utgångsläget. <b>Reducerat</b> och <b>Matematiskt</b> utgår från
      hela tecken och kostar mer för samma chans.</p>
    <p>Bygg helst den sista timmen före stopp. Då ligger strecken nära slutläget.</p>
  </details>
}
