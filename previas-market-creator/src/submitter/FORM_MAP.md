# Prévias Form Field Map

> **STATUS: NOT YET MAPPED**
> Run `make inspect` (or `python scripts/inspect_form.py`) with your credentials
> to discover the real selectors, then update this file and `FORM_SELECTORS` in `form_filler.py`.

## How to Discover Selectors

```bash
PREVIAS_EMAIL=your@email.com PREVIAS_PASSWORD=yourpassword HEADLESS=false python scripts/inspect_form.py
```

The script will:
1. Log in to Prévias
2. Navigate to the market creation form
3. Print all form fields, their names, IDs, and types
4. Save the page HTML to `data/previas_form.html`

## Fields to Document

| Field | Selector | Type | Notes |
|-------|----------|------|-------|
| Pergunta | `???` | input/textarea | max 200 chars |
| Contexto | `???` | textarea | |
| Regras de Resolução | `???` | textarea/list | |
| Fonte de Verificação | `???` | input[url] | |
| Categoria | `???` | select/dropdown | values: Politica, Economia, ... |
| Data de Verificação | `???` | date input | format: dd/mm/aaaa HH:MM |
| Data Fechamento Captação | `???` | date input | |
| Opções | `???` | radio/checkbox/input | Sim/Não or custom |
| Tipo de Oferta | `???` | select/radio | "Oferta Privada" |
| Submit | `???` | button | |

## CAPTCHA
- [ ] Is there CAPTCHA on login?
- [ ] Is there CAPTCHA on form submission?
- [ ] What type? (hCaptcha, reCaptcha, Cloudflare Turnstile)

## CSRF / Dynamic Fields
- [ ] Are there hidden CSRF tokens?
- [ ] Are any fields loaded via XHR/async?
- [ ] Does the form require JS interaction (date pickers, etc.)?

## Success Indicators
- [ ] URL after successful submission: `???`
- [ ] Success message text: `???`
- [ ] Is there an email confirmation?
