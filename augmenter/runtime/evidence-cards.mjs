import fs from 'node:fs/promises';
import path from 'node:path';
import {assert, writeJson} from './io.mjs';

const ID = /^[a-z0-9][a-z0-9-]{0,79}$/;

export async function stageEvidenceMemory(directory, cards, retired = []) {
  const evidence = path.join(directory, 'evidence');
  const testing = path.join(directory, 'test-augmenter');
  await fs.mkdir(path.join(evidence, 'cards'), {recursive:true});
  await fs.mkdir(testing, {recursive:true});
  const entries = ['# Memory'];
  if (await fs.access(path.join(directory,'library','INDEX.md')).then(()=>true,()=>false)) entries.push('- [Proposer](library/INDEX.md)');
  entries.push('- [Geometry evidence](evidence/INDEX.md)','- [Test Augmenter](test-augmenter/INDEX.md)');
  await fs.writeFile(path.join(directory, 'INDEX.md'),entries.join('\n')+'\n');
  for (const id of retired) {
    assert(ID.test(id),'invalid retired card ID');
    await fs.unlink(path.join(evidence,'cards',id+'.yaml')).catch(error=>{if(error.code!=='ENOENT')throw error;});
  }
  const label = card => [card.question, ...Object.entries(card.match??{}).flatMap(([field,values])=>
    [values].flat().slice(0,4).map(value=>field+'='+value))].map(value=>value.replace(/\s+/g,' ').slice(0,160)).join(' · ');
  const cardRows = cards.map(card => `- [${card.id}](cards/${card.id}.yaml) — ${label(card)}`);
  await fs.writeFile(path.join(evidence, 'INDEX.md'), ['# Geometry evidence', ...cardRows, ''].join('\n'));
  for (const card of cards) await writeJson(path.join(evidence, 'cards', card.id+'.yaml'), card);
  await fs.writeFile(path.join(testing,'INDEX.md'), ['# Test Augmenter memory',
    ...cards.filter(card => card.test_design.length).map(card => `- [${card.id}](../evidence/cards/${card.id}.yaml) — ${label(card)}`), ''].join('\n'));
}
