#!/usr/bin/env node
/** Hook PreToolUse do invest-lab. Exit 2 bloqueia e devolve o motivo ao Claude. */
const fs = require('fs');
let entrada = {};
try { entrada = JSON.parse(fs.readFileSync(0, 'utf8') || '{}'); } catch (_) {}
const cmd = (entrada.tool_input?.command || '').trim();
const REGRAS = [
  { re: /\brm\s+(-\w*r\w*f|-\w*f\w*r)\w*\s/, why: 'apagar em massa' },
  { re: /git\s+push\s+.*(--force|-f\b)/, why: 'force push' },
  { re: /git\s+add\s+.*(-f|--force)\b.*dados/, why: 'commitar dados pessoais (dados/ está no .gitignore)' },
  { re: /\b(rm|del|Remove-Item)\b[^|;&]*ofertas\.json/i, why: 'apagar as ofertas salvas do usuário' },
];
for (const { re, why } of REGRAS) if (re.test(cmd)) {
  process.stderr.write(`Bloqueado pelo invest-lab: ${why}. Peça autorização ao usuário.\nComando: ${cmd}\n`);
  process.exit(2);
}
process.exit(0);
