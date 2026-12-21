/* Frames: draws a Deck at its natural size and scales it to fit its box. */
(function () {
  const SIZES = { phone: [820, 380], upright: [390, 800], windows: [1180, 720] };

  function framed(box, opts) {
    box.innerHTML = '';
    const view = opts.view === 'phone' && opts.upright ? 'upright' : opts.view;
    const [w, h] = SIZES[view];
    const dev = document.createElement('div');
    const root = document.createElement('div');
    dev.className = 'device ' + (opts.view === 'phone' ? 'device-phone' + (opts.upright ? ' device-up' : '') : 'device-win');
    const pad = opts.view === 'phone' ? 28 : 0;
    dev.style.width = (w + pad) + 'px'; dev.style.height = (h + pad) + 'px';
    root.style.width = w + 'px'; root.style.height = h + 'px';
    dev.appendChild(root);
    box.appendChild(dev);
    const deck = new DeskMatDeck(root, opts);
    const fit = () => {
      const fill = box.hasAttribute('data-fill');
      const bw = box.clientWidth, bh = fill ? box.clientHeight : 99999;
      const k = Math.min(opts.maxScale || 1, bw / (w + pad), bh / (h + pad));
      dev.style.transform = `translateX(-50%) scale(${k})`;
      dev.style.top = fill ? Math.max(0, (bh - (h + pad) * k) / 2) + 'px' : '0px';
      if (!fill) box.style.height = Math.ceil((h + pad) * k) + 'px';
    };
    new ResizeObserver(fit).observe(box);
    fit();
    return deck;
  }

  window.DeskMatFrame = framed;
})();
