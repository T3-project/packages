const filters = document.querySelector('#filters')
if (filters) {
  const [query, platform, category] = filters.children
  const cards = [...document.querySelectorAll('article[data-platform]')]
  const normalize = text => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replaceAll('đ', 'd')
  const refresh = () => {
    const term = normalize(query.value.trim())
    for (const card of cards) {
      card.hidden = !normalize(card.textContent).includes(term)
        || Boolean(platform.value && !card.dataset.platform.split(' ').includes(platform.value))
        || Boolean(category.value && card.dataset.category !== category.value)
    }
    document.querySelector('[role="status"]').hidden = cards.some(card => !card.hidden)
  }
  filters.hidden = false
  filters.addEventListener('input', refresh)
  filters.addEventListener('change', refresh)
  refresh()
}
