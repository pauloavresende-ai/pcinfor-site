/* Decoração de Natal: neve, faixa vermelha e luzes.
   Liga-se sozinha de 1 de dezembro a 6 de janeiro e desliga-se depois.
   Para desligar antes, mudar NATAL_LIGADO para false. */
(function () {
  var NATAL_LIGADO = true;
  var hoje = new Date(), mes = hoje.getMonth(), dia = hoje.getDate();
  var epoca = mes === 11 || (mes === 0 && dia <= 6);
  if (!NATAL_LIGADO || !epoca) return;

  document.documentElement.classList.add('natal');

  function decorar() {
    /* Faixa do topo: selo "Natal" */
    var lingua = (document.documentElement.getAttribute('lang') || 'pt').slice(0, 2).toLowerCase();
    var textos = {
      pt: ['Natal', 'preços Black Friday'], en: ['Christmas', 'Black Friday prices'],
      fr: ['Noël', 'prix Black Friday'], es: ['Navidad', 'precios Black Friday'],
      de: ['Weihnachten', 'Black-Friday-Preise'], zh: ['圣诞', '黑色星期五价格']
    }[lingua] || ['Natal', 'preços Black Friday'];
    var selos = document.querySelectorAll('.bf .bf-selo');
    for (var i = 0; i < selos.length; i++) {
      selos[i].textContent = textos[0];
      var forte = selos[i].parentNode.querySelector('strong');
      if (forte) forte.textContent = textos[1];
    }

    /* Neve (não aparece a quem pediu menos animações) */
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    var neve = document.createElement('div');
    neve.className = 'neve';
    neve.setAttribute('aria-hidden', 'true');
    var total = window.innerWidth < 600 ? 22 : 45;
    var formas = ['❄', '❅', '•', '❆', '•'];
    for (var n = 0; n < total; n++) {
      var f = document.createElement('span');
      f.textContent = formas[n % formas.length];
      var tam = 8 + Math.random() * 14;
      f.style.left = (Math.random() * 100) + '%';
      f.style.fontSize = tam + 'px';
      f.style.opacity = (0.55 + Math.random() * 0.45).toFixed(2);
      f.style.animationDuration = (9 + Math.random() * 12).toFixed(1) + 's, ' + (3 + Math.random() * 3).toFixed(1) + 's';
      f.style.animationDelay = (-Math.random() * 20).toFixed(1) + 's, ' + (-Math.random() * 5).toFixed(1) + 's';
      neve.appendChild(f);
    }
    document.body.appendChild(neve);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', decorar);
  else decorar();
})();
