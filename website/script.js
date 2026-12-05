const copyButton = document.querySelector('#copy-command');
if (copyButton) {
  copyButton.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(copyButton.dataset.command);
      copyButton.textContent = 'Copied · run it locally';
      setTimeout(() => { copyButton.innerHTML = 'Copy benchmark <span aria-hidden="true">↗</span>'; }, 1800);
    } catch (_error) {
      copyButton.textContent = 'Copy unavailable';
    }
  });
}

const links = [...document.querySelectorAll('.site-header nav a')];
const sections = [...document.querySelectorAll('main section[id]')];
if ('IntersectionObserver' in window) {
  const observer = new IntersectionObserver(entries => {
    const visible = entries.filter(entry => entry.isIntersecting).sort((a,b) => b.intersectionRatio-a.intersectionRatio)[0];
    if (!visible) return;
    links.forEach(link => { link.style.color = link.getAttribute('href') === `#${visible.target.id}` ? '#f2f2f2' : ''; });
  }, {threshold:[.25,.5], rootMargin:'-20% 0px -55%'});
  sections.forEach(section => observer.observe(section));
}
