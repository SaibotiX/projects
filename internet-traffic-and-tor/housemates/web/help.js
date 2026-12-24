'use strict';
const own = document.getElementById('own'), router = document.getElementById('router'), line = document.getElementById('line');
const clean = input => /^[0-9a-fA-F.:]+$/.test(input.value.trim()) ? input.value.trim() : '…';
const tell = () => { line.textContent = 'sudo python3 start.py --home --listen ' + clean(own) + ' --upstream ' + clean(router); };
own.oninput = router.oninput = tell;
tell();
