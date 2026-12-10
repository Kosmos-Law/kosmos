/**
 * Alpine.js Components
 * Replacement for Bootstrap JS dropdowns and modals
 */

document.addEventListener('alpine:init', () => {

  /**
   * Dropdown Component
   * Usage: <div class="dropdown" x-data="dropdown()">
   *          <button x-ref="button" @click="toggle()" :aria-expanded="open">
   *          <ul class="dropdown-menu" x-ref="menu" x-show="open" @click="close()">
   * Note: We intentionally omit x-transition to avoid sub-pixel layout shifts
   */
  /**
   * Check Select: a set of choices behind a button, ticked in a dropdown
   * of check rows (templates/components/check-select.html). The button
   * reads what is ticked: the empty label with nothing, one choice by
   * name, more by their number.
   */
  Alpine.data('checkSelect', (empty, many = 'assigned') => ({
    label: empty,
    root: null,

    init() {
      // $el is the element an expression runs on (a row's checkbox, on a
      // change), so the select's own element is kept from here
      this.root = this.$el;
    },

    refresh() {
      const ticked = Array.from(
        this.root.querySelectorAll('input[type="checkbox"]:checked')
      ).map((input) => input.dataset.label);
      if (ticked.length === 0) {
        this.label = empty;
      } else if (ticked.length === 1) {
        this.label = ticked[0];
      } else {
        this.label = `${ticked.length} ${many}`;
      }
    },
  }));

  /**
   * Dropdown Select: one choice from a dropdown, in place of a select
   * (templates/components/dropdown-select.html). A pick goes into the
   * hidden field and fires its change, as a select's would, so forms and
   * handlers listening for one hear it; the button reads the choice and
   * the menu marks it. An input event on the field (a script setting its
   * value) brings the button and menu up to date without a change.
   */
  Alpine.data('dropdownSelect', () => ({
    label: '',
    root: null,

    init() {
      this.root = this.$el;
      this.sync();
    },

    field() {
      return this.root.querySelector('input[type="hidden"]');
    },

    sync() {
      const value = this.field().value;
      let chosen = null;
      this.root.querySelectorAll('.dropdown-item[data-value]').forEach((item) => {
        const on = item.dataset.value === value;
        item.classList.toggle('active', on);
        if (on) chosen = item;
      });
      if (chosen) this.label = chosen.dataset.label;
    },

    pick(item) {
      const field = this.field();
      if (field.value === item.dataset.value) return;
      field.value = item.dataset.value;
      this.sync();
      field.dispatchEvent(new Event('change', { bubbles: true }));
    },
  }));

  /**
   * Combobox: one choice from a list, by typing into a text field
   * (templates/components/matter-combobox.html, the form's MatterSelect).
   * Clicking or tabbing in selects the field's text and opens the list;
   * typing narrows it (each row's data-name, lower case) and highlights
   * the first match; the arrow keys move the highlight. Enter takes the
   * highlighted row and moves to the form's next field; Tab takes it too,
   * when something was typed, and moves on as Tab does. Escape, or
   * leaving without a choice, puts back the chosen label. A choice goes
   * into the hidden field and fires its change, as a select's would.
   */
  Alpine.data('combobox', () => ({
    open: false,
    q: '',
    typed: false,
    entering: false,
    quiet: false,
    active: -1,
    label: '',

    init() {
      this.label = this.$refs.input.value;
      // An autofocus field takes the cursor when its modal opens, with
      // the list closed: typing, a click or an arrow key opens it
      this.quiet = this.$refs.input.hasAttribute('autofocus');
    },

    rows() {
      return Array.from(this.$refs.menu.querySelectorAll('li[data-value]'));
    },

    matches(row) {
      const q = this.q.trim().toLowerCase();
      return !q || (row.dataset.name !== '' && row.dataset.name.includes(q));
    },

    shown() {
      return this.rows().filter((row) => this.matches(row));
    },

    openMenu() {
      if (this.open) return;
      document.querySelectorAll('.dropdown-menu.show').forEach((menu) => {
        if (menu !== this.$refs.menu) menu.classList.remove('show');
      });
      this.open = true;
      this.$nextTick(() => this.place());
    },

    // Fixed under the field, its width, so a modal's edge does not clip it
    place() {
      const menu = this.$refs.menu;
      const rect = this.$refs.input.getBoundingClientRect();
      menu.style.position = 'fixed';
      menu.style.top = `${rect.bottom + 4}px`;
      menu.style.left = `${rect.left}px`;
      menu.style.minWidth = `${rect.width}px`;
      menu.style.maxHeight = `${Math.max(160, window.innerHeight - rect.bottom - 16)}px`;
    },

    close() {
      this.open = false;
      this.q = '';
      this.typed = false;
      this.active = -1;
    },

    enter() {
      if (this.quiet) {
        this.quiet = false;
        this.$refs.input.select();
        return;
      }
      this.entering = true;
      this.q = '';
      this.typed = false;
      this.active = this.shown().findIndex(
        (row) => row.dataset.value === this.$refs.value.value
      );
      this.openMenu();
      // At once, not on the next tick: a letter typed straight after
      // would be selected and typed over
      this.$refs.input.select();
    },

    // A click that brought the cursor in: its mouse-up has put the caret
    // where it landed, so the text is selected again, for typing over
    clicked() {
      this.openMenu();
      if (this.entering) this.$refs.input.select();
      this.entering = false;
    },

    // A press on the field while it has the cursor and its list is closed
    // (a modal opened on it): the list opens and the text stays selected,
    // for typing over, where the press would have dropped the selection
    pressed(event) {
      if (this.open || document.activeElement !== this.$refs.input) return;
      event.preventDefault();
      this.$refs.input.select();
      this.openMenu();
    },

    input() {
      this.entering = false;
      this.q = this.$refs.input.value;
      this.typed = true;
      this.active = 0;
      this.openMenu();
      this.$nextTick(() => this.scrollToActive());
    },

    scrollToActive() {
      this.shown()[this.active]?.scrollIntoView({ block: 'nearest' });
    },

    isActive(row) {
      return this.active >= 0 && this.shown().indexOf(row) === this.active;
    },

    pick(row) {
      const field = this.$refs.value;
      this.label = row.dataset.label;
      this.$refs.input.value = this.label;
      this.close();
      if (field.value !== row.dataset.value) {
        field.value = row.dataset.value;
        field.dispatchEvent(new Event('change', { bubbles: true }));
      }
    },

    restore() {
      this.$refs.input.value = this.label;
      this.close();
    },

    // The form's next field after this one, in the order Tab takes: the
    // fields with a tabindex by their number, then the rest as they come
    next() {
      const form = this.$el.closest('form');
      if (!form) return;
      const fields = Array.from(
        form.querySelectorAll('input, select, textarea, button')
      ).filter(
        (el) => el.type !== 'hidden' && !el.disabled && el.tabIndex >= 0
          && el.offsetParent !== null
      );
      const numbered = fields
        .filter((el) => el.tabIndex > 0)
        .sort((a, b) => a.tabIndex - b.tabIndex);
      const order = numbered.concat(fields.filter((el) => el.tabIndex === 0));
      order[order.indexOf(this.$refs.input) + 1]?.focus();
    },

    key(event) {
      const shown = this.shown();
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        this.openMenu();
        const step = event.key === 'ArrowDown' ? 1 : -1;
        this.active = Math.min(Math.max(this.active + step, 0), shown.length - 1);
        this.$nextTick(() => this.scrollToActive());
      } else if (event.key === 'Enter') {
        // Never submits the form from here
        event.preventDefault();
        const row = shown[this.active] || shown[0];
        if (this.open && row) this.pick(row);
        else this.restore();
        this.next();
      } else if (event.key === 'Tab') {
        const row = shown[this.active] || shown[0];
        if (this.typed && row) this.pick(row);
        else this.restore();
      } else if (event.key === 'Escape' && this.open) {
        // The choice back, selected, so typing starts afresh
        event.stopPropagation();
        this.restore();
        this.$refs.input.select();
      }
    },

    // Focus left the field and its list without a choice
    leave(event) {
      if (!this.$el.contains(event.relatedTarget)) this.restore();
    },
  }));

  Alpine.data('dropdown', () => ({
    open: false,

    toggle() {
      if (this.open) {
        this.close();
      } else {
        this.openDropdown();
      }
    },

    openDropdown() {
      // Close any other open dropdowns first
      document.querySelectorAll('.dropdown-menu.show').forEach(menu => {
        menu.classList.remove('show');
      });

      this.open = true;
      this.$nextTick(() => {
        this.position();
        this.$refs.menu?.classList.add('show');
      });
    },

    close() {
      this.open = false;
      this.$refs.menu?.classList.remove('show');
      this.resetPosition();
    },

    // Open at a pointer position (right-click context menus): the same
    // menu and actions, anchored to the cursor instead of the button and
    // kept inside the viewport.
    openAt(x, y) {
      document.querySelectorAll('.dropdown-menu.show').forEach(menu => {
        menu.classList.remove('show');
      });
      this.open = true;
      this.$nextTick(() => {
        const menu = this.$refs.menu;
        if (!menu) return;
        menu.style.position = 'fixed';
        menu.style.top = `${y}px`;
        menu.style.left = `${x}px`;
        menu.style.right = 'auto';
        menu.style.bottom = 'auto';
        menu.classList.add('show');
        this.$nextTick(() => {
          const menuRect = menu.getBoundingClientRect();
          if (menuRect.right > window.innerWidth - 8) {
            menu.style.left = `${Math.max(8, window.innerWidth - 8 - menuRect.width)}px`;
          }
          if (menuRect.bottom > window.innerHeight - 8) {
            menu.style.top = `${Math.max(8, window.innerHeight - 8 - menuRect.height)}px`;
          }
        });
      });
    },

    position() {
      const menu = this.$refs.menu;
      const button = this.$refs.button;
      if (!menu || !button) return;

      const rect = button.getBoundingClientRect();

      // Use fixed positioning to escape overflow constraints
      menu.style.position = 'fixed';
      menu.style.top = `${rect.bottom + 4}px`;
      menu.style.left = `${rect.left}px`;
      menu.style.right = 'auto';
      menu.style.bottom = 'auto';
      if (button.tagName === 'BUTTON' || button.classList.contains('dropdown-match-width')) {
        menu.style.minWidth = `${rect.width}px`;
      }

      // Check if menu would overflow viewport and adjust
      this.$nextTick(() => {
        // A menu marked dropdown-menu-end ends at its button's right edge
        // (a button at the end of a row). Any other menu that would run off
        // the right of the screen (a phone) does the same. The width is
        // measured with the menu moved left first, so a menu squeezed
        // against the edge is not measured, and wrapped, at that width.
        // (x-show may not have revealed the menu yet, and a hidden menu
        // measures 0, so it is displayed for the measurement.)
        const display = menu.style.display;
        menu.style.display = 'block';
        if (menu.classList.contains('dropdown-menu-end')
            || menu.getBoundingClientRect().right > window.innerWidth - 8) {
          menu.style.left = '8px';
          const width = menu.getBoundingClientRect().width;
          menu.style.left = `${Math.max(8, rect.right - width)}px`;
        }
        menu.style.display = display;
        const menuRect = menu.getBoundingClientRect();
        const spaceBelow = window.innerHeight - rect.bottom;
        const spaceAbove = rect.top;

        // Only flip up if menu truly doesn't fit below AND there's more room above
        if (menuRect.height > spaceBelow && spaceAbove > spaceBelow) {
          const flippedTop = rect.top - menuRect.height - 4;
          if (flippedTop >= 8) {
            menu.style.top = `${flippedTop}px`;
          } else {
            // Constrain to viewport
            menu.style.top = '8px';
            menu.style.maxHeight = `${rect.top - 16}px`;
            menu.style.overflowY = 'auto';
          }
        } else if (menuRect.bottom > window.innerHeight) {
          // Keep below but constrain height
          menu.style.maxHeight = `${spaceBelow - 16}px`;
          menu.style.overflowY = 'auto';
        }

        // Align to right edge if would overflow right
        if (menuRect.right > window.innerWidth - 8) {
          menu.style.left = 'auto';
          menu.style.right = `${window.innerWidth - rect.right}px`;
        }
      });
    },

    resetPosition() {
      const menu = this.$refs.menu;
      if (!menu) return;
      menu.style.position = '';
      menu.style.top = '';
      menu.style.left = '';
      menu.style.right = '';
      menu.style.bottom = '';
      menu.style.minWidth = '';
      menu.style.maxHeight = '';
      menu.style.overflowY = '';
    },

    // Close on click outside
    handleClickOutside(event) {
      if (this.open && !this.$el.contains(event.target)) {
        this.close();
      }
    },

    // Close on escape key
    handleEscape(event) {
      if (this.open && event.key === 'Escape') {
        this.close();
        this.$refs.button?.focus();
      }
    },

    // Close when clicking any link or button inside the menu
    handleMenuClick(event) {
      const clickedElement = event.target.closest('a, button');
      if (clickedElement && this.$refs.menu?.contains(clickedElement)) {
        this.close();
      }
    },

    init() {
      // Bind event listeners
      this._clickOutsideHandler = this.handleClickOutside.bind(this);
      this._escapeHandler = this.handleEscape.bind(this);
      this._menuClickHandler = this.handleMenuClick.bind(this);

      document.addEventListener('click', this._clickOutsideHandler);
      document.addEventListener('keydown', this._escapeHandler);
      this.$el.addEventListener('click', this._menuClickHandler);
    },

    destroy() {
      document.removeEventListener('click', this._clickOutsideHandler);
      document.removeEventListener('keydown', this._escapeHandler);
      this.$el.removeEventListener('click', this._menuClickHandler);
    }
  }));


  /**
   * Modal Component
   * Usage: Applied to #htmx-modal-container
   * Listens for custom events: 'open-modal', 'close-modal'
   */
  Alpine.data('modal', () => ({
    isOpen: false,

    open() {
      // A reopen within close()'s fade window must cancel the pending
      // wipe, or the timer hides and empties the new modal 150ms in
      if (this._closeTimer) {
        clearTimeout(this._closeTimer);
        this._closeTimer = null;
      }
      if (this.isOpen) return;
      this.isOpen = true;

      // Add backdrop
      let backdrop = document.querySelector('.modal-backdrop');
      if (!backdrop) {
        backdrop = document.createElement('div');
        backdrop.className = 'modal-backdrop fade show';
        document.body.appendChild(backdrop);
      }

      this.$el.classList.add('show');
      this.$el.style.display = 'block';
      document.body.style.overflow = 'hidden';
      document.body.classList.add('modal-open');

      // Focus first autofocus element or first focusable
      this.$nextTick(() => {
        const autofocus = this.$el.querySelector('[autofocus]');
        if (autofocus) {
          autofocus.focus();
        }
      });
    },

    close() {
      if (!this.isOpen) return;
      this.isOpen = false;
      this.$el.classList.remove('show');

      // Remove backdrop
      const backdrop = document.querySelector('.modal-backdrop');
      if (backdrop) backdrop.remove();

      // Allow fade transition
      this._closeTimer = setTimeout(() => {
        this._closeTimer = null;
        this.$el.style.display = 'none';
        document.body.style.overflow = '';
        document.body.classList.remove('modal-open');
        // Clear modal content
        this.$el.innerHTML = '';
      }, 150);
    },

    handleBackdropClick(event) {
      // Clicking outside the modal does not close it
      // Users must explicitly close via button or Escape key
    },

    init() {
      // Listen for custom events
      window.addEventListener('open-modal', () => this.open());
      window.addEventListener('close-modal', () => this.close());

      // Escape key closes modal. A confirmation prompt sitting over the
      // dialog takes Esc for itself (confirmModal.handleKeydown fires on the
      // same keypress); closing the dialog underneath too would lose the form.
      document.addEventListener('keydown', (e) => {
        if (this.isOpen && e.key === 'Escape' && !confirmPromptOpen()) {
          e.preventDefault();
          this.close();
        }
      });

      // Backdrop click
      this.$el.addEventListener('click', (e) => this.handleBackdropClick(e));
    }
  }));


  /**
   * Confirm Modal Component
   * A styled replacement for browser's native confirm() dialog
   * Usage: Applied to #confirm-modal-container
   */
  Alpine.data('confirmModal', () => ({
    isOpen: false,
    title: '',
    message: '',
    confirmText: 'Confirm',
    cancelText: 'Cancel',
    isDangerous: false,
    confirmClass: '',
    onConfirm: null,
    onCancel: null,

    show(options) {
      this.title = options.title || 'Confirm';
      this.message = options.message || 'Are you sure?';
      this.confirmText = options.confirmText || 'Confirm';
      this.cancelText = options.cancelText || 'Cancel';
      this.isDangerous = options.isDangerous !== false;
      this.confirmClass = options.confirmClass || '';
      this.onConfirm = options.onConfirm || null;
      this.onCancel = options.onCancel || null;
      this.isOpen = true;

      // Focus the cancel button by default for safety
      this.$nextTick(() => {
        const cancelBtn = this.$el.querySelector('.confirm-modal-cancel');
        if (cancelBtn) cancelBtn.focus();
      });
    },

    confirm() {
      this.isOpen = false;
      if (this.onConfirm) this.onConfirm();
      this.reset();
    },

    cancel() {
      this.isOpen = false;
      if (this.onCancel) this.onCancel();
      this.reset();
    },

    reset() {
      this.onConfirm = null;
      this.onCancel = null;
    },

    handleKeydown(event) {
      if (!this.isOpen) return;
      if (event.key === 'Escape') {
        this.cancel();
      } else if (event.key === 'Enter') {
        // Only confirm on Enter if the confirm button is focused
        if (document.activeElement?.classList.contains('confirm-modal-confirm')) {
          this.confirm();
        }
      }
    }
  }));

  /**
   * Activity Report chart toggle
   * Owns only the By User / By Matter and Hours / Fees UI state; the Chart.js
   * instance itself is managed by activity-chart.js. Re-seeds from the chart
   * module on init so the selection survives HTMX re-swaps of the report.
   */
  Alpine.data('activityChartToggle', () => ({
    dimension: 'user',
    metric: 'fees',

    init() {
      const last = window.KosmosActivityChart &&
        window.KosmosActivityChart._stateFor('activity-chart');
      if (last) {
        this.dimension = last.dimension;
        this.metric = last.metric;
      }
    },

    setDimension(d) {
      this.dimension = d;
      window.KosmosActivityChart &&
        window.KosmosActivityChart.update('activity-chart', { dimension: d });
    },

    setMetric(m) {
      this.metric = m;
      window.KosmosActivityChart &&
        window.KosmosActivityChart.update('activity-chart', { metric: m });
    },
  }));

  /**
   * WIP donut metric toggle (Gross / Net / Comp). Bound per donut canvas; the
   * chart instance is managed by activity-chart.js. Re-seeds from the chart
   * module on init so the selection survives HTMX re-swaps.
   */
  Alpine.data('donutToggle', (canvasId) => ({
    metric: 'net',

    // One donut's id, or several that share the one toggle (the WIP
    // report's By User and By Matter donuts)
    canvasIds: [].concat(canvasId),

    init() {
      const last = window.KosmosActivityChart &&
        window.KosmosActivityChart._donutStateFor(this.canvasIds[0]);
      if (last) {
        this.metric = last.metric;
      }
    },

    setMetric(m) {
      this.metric = m;
      if (!window.KosmosActivityChart) return;
      this.canvasIds.forEach((id) =>
        window.KosmosActivityChart.updateDonut(id, { metric: m }));
    },
  }));

  /**
   * Which section of a report is on the page (its chart or its table, By
   * User or By Matter): the sections are shown one at a time from a button
   * group, not stacked down the page. `views` lists them, the first being
   * the default. The choice is kept per report on this device, so it holds
   * across the report's HTMX re-swaps and the next visit.
   */
  Alpine.data('reportView', (key, views) => ({
    view: views[0],

    init() {
      let saved = null;
      try {
        saved = localStorage.getItem('report-view:' + key);
      } catch (e) {
        saved = null;
      }
      if (views.includes(saved)) this.view = saved;
    },

    setView(v) {
      this.view = v;
      try {
        localStorage.setItem('report-view:' + key, v);
      } catch (e) {
        /* private mode: the choice lasts until the next swap */
      }
    },
  }));

  /**
   * WIP By User / By Matter toggle (admin dashboard). Switches which table is
   * shown and re-renders the shared donut from the matching embedded payload.
   */
  Alpine.data('wipDimensionToggle', () => ({
    dim: 'matter',

    setDim(d) {
      this.dim = d;
      const dataId = d === 'matter' ? 'wip-admin-matter-data' : 'wip-admin-user-data';
      window.KosmosActivityChart &&
        window.KosmosActivityChart.renderDonut('wip-admin-chart', dataId, { metric: 'net' });
    },
  }));

});


// True while the styled confirm() replacement (#confirm-modal) is showing.
function confirmPromptOpen() {
  const el = document.getElementById('confirm-modal');
  if (!el || typeof Alpine === 'undefined') return false;
  try {
    return Boolean(Alpine.$data(el)?.isOpen);
  } catch (err) {
    return false;
  }
}

// True when a response's HX-Toast or HX-Toasts headers (utils/toasts.py)
// include an error toast.
function carriesErrorToast(xhr) {
  const toasts = [];
  for (const header of ['HX-Toast', 'HX-Toasts']) {
    const raw = xhr.getResponseHeader(header);
    if (!raw) continue;
    try {
      const parsed = JSON.parse(raw);
      toasts.push(...(Array.isArray(parsed) ? parsed : [parsed]));
    } catch (err) {
      // An unreadable header carries no toast toasts.js could show either.
    }
  }
  return toasts.some((t) => t && t.type === 'error');
}

/**
 * HTMX Integration for Modal
 * Replaces Bootstrap modal hooks in main.js
 */
document.addEventListener('DOMContentLoaded', () => {

  // Helper to check if target is the modal container
  function isModalTarget(target) {
    if (!target) return false;
    return target.id === 'htmx-modal-container' ||
           target.id === 'htmx-modal-content' ||
           target.closest('#htmx-modal-container');
  }

  // Open modal when HTMX swaps content into modal container. Only a swap of
  // the container itself may open — a swap NESTED inside the modal (e.g. a
  // search input refreshing its results div) must not, because this delayed
  // open can race close()'s 150ms wipe timer and resurrect a half-closed
  // modal with a freshly orphaned backdrop that blocks the whole page.
  // While the modal is open the re-dispatch was a no-op anyway.
  document.body.addEventListener('htmx:afterSwap', (e) => {
    const t = e.detail.target;
    if (t && t.id === 'htmx-modal-container' && e.detail.xhr.response) {
      // Small delay to ensure Alpine has processed new content
      setTimeout(() => {
        window.dispatchEvent(new CustomEvent('open-modal'));
      }, 10);
    }
  });

  // Close modal on empty response
  document.body.addEventListener('htmx:beforeSwap', (e) => {
    if (isModalTarget(e.detail.target) && !e.detail.xhr.response) {
      window.dispatchEvent(new CustomEvent('close-modal'));
      e.detail.shouldSwap = false;
    }
  });

  // Close modal on 204 status (successful form submission, no content).
  // A 204 that carries an error toast is a refusal: the modal stays open so
  // the user can correct the form (see docs/dev/conventions/htmx-alpine.md).
  document.body.addEventListener('htmx:afterRequest', (e) => {
    if (e.detail.xhr.status === 204 && !carriesErrorToast(e.detail.xhr)) {
      window.dispatchEvent(new CustomEvent('close-modal'));
    }
  });

  // Close modal on closeModal HX-Trigger event
  document.body.addEventListener('closeModal', () => {
    window.dispatchEvent(new CustomEvent('close-modal'));
  });

  // Intercept hx-confirm to use custom modal instead of browser confirm
  document.body.addEventListener('htmx:confirm', (e) => {
    // Only intercept if there's an hx-confirm attribute (e.detail.question has a value)
    if (!e.detail.question) {
      return;
    }

    const confirmModal = document.getElementById('confirm-modal');
    if (!confirmModal) {
      // Fall back to browser confirm if modal not present
      return;
    }

    e.preventDefault();

    const message = e.detail.question;
    const triggerEl = e.detail.elt;

    // Check for custom confirm options in data attributes
    const title = triggerEl.dataset.confirmTitle || 'Confirm';
    const confirmText = triggerEl.dataset.confirmText || 'Delete';
    const cancelText = triggerEl.dataset.cancelText || 'Cancel';
    const confirmStyle = triggerEl.dataset.confirmStyle || 'danger';

    // Get Alpine component and show modal
    const component = Alpine.$data(confirmModal);
    component.show({
      title: title,
      message: message,
      confirmText: confirmText,
      cancelText: cancelText,
      isDangerous: confirmStyle === 'danger',
      confirmClass: 'btn-' + confirmStyle,
      onConfirm: () => {
        e.detail.issueRequest(true);
      }
    });
  });

});


/**
 * Global showConfirm() function
 * Promise-based replacement for browser's native confirm()
 * Usage: if (await showConfirm({ message: 'Delete this?' })) { ... }
 *
 * Options:
 *   - message: The confirmation message (required)
 *   - title: Modal title (default: 'Confirm')
 *   - confirmText: Confirm button text (default: 'Confirm')
 *   - cancelText: Cancel button text (default: 'Cancel')
 *   - isDangerous: Style as dangerous action (default: true)
 */
window.showConfirm = function(options) {
  return new Promise((resolve) => {
    const confirmModal = document.getElementById('confirm-modal');
    if (!confirmModal) {
      // Fall back to browser confirm if modal not present
      resolve(confirm(options.message || 'Are you sure?'));
      return;
    }

    const component = Alpine.$data(confirmModal);
    component.show({
      title: options.title || 'Confirm',
      message: options.message || 'Are you sure?',
      confirmText: options.confirmText || 'Confirm',
      cancelText: options.cancelText || 'Cancel',
      isDangerous: options.isDangerous !== false,
      onConfirm: () => resolve(true),
      onCancel: () => resolve(false)
    });
  });
};
