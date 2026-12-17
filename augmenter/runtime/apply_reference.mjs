import {assert,inventory,mustCommand} from './io.mjs';
import {digest} from './evidence.mjs';

export async function applyReference(baseline, target, patch) {
  const args=['patch','--batch','--forward','-p1','-d',target,'-i',patch];
  await mustCommand([...args,'--dry-run']);
  await mustCommand(args);
  assert(digest(await inventory(baseline))!==digest(await inventory(target)),
    'reference patch did not change the source tree');
}
