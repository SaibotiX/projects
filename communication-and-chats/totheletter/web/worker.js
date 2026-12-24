import * as E from './engine.js';
onmessage = ({ data: { job, sheet, now, part, parts } }) => {
  try {
    let result;
    if (job === 'fox') result = E.measure(sheet, true);
    if (job === 'lamb') { const l = E.lamb(sheet); result = { ...l, punished: E.punished(sheet, l.days) }; }
    if (job === 'holes') result = E.holes(sheet, now, (n) => n % parts === part);
    if (job === 'missing') result = E.missing(sheet, now);
    postMessage({ job, part, result });
  } catch (e) { postMessage({ job, part, error: e.message }); }
};
