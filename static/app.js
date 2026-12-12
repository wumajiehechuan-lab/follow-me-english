(() => {
  'use strict';

  /* ------------------------------------------------------------ 常量与状态 */

  const TYPE_LABELS = { word: '单词', phrase: '短语', sentence: '句子' };
  const PREF_KEY = 'follow-me-en:prefs';
  const POLL_INTERVAL = 20000;

  const SPEAKER_ICON =
    '<svg viewBox="0 0 24 24" style="fill:currentColor;stroke:none" aria-hidden="true">' +
    '<path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 7.97v8.05A4.47 4.47 0 0 0 16.5 12zM14 3.23v2.06a6.99 6.99 0 0 1 0 13.42v2.06a9 9 0 0 0 0-17.54z"/></svg>';

  const state = {
    folders: [],
    pages: [],
    currentPage: null,
    filter: 'all',
    query: '',
    matchIds: null,
    lastSignature: '',
  };

  const collapsed = new Set(loadPrefs().collapsed || []);

  /* ------------------------------------------------------------ 基础工具 */

  const $ = (selector, root = document) => root.querySelector(selector);

  function escapeHtml(value) {
    return String(value === null || value === undefined ? '' : value).replace(/[&<>"']/g, (ch) => {
      switch (ch) {
        case '&':
          return '&amp;';
        case '<':
          return '&lt;';
        case '>':
          return '&gt;';
        case '"':
          return '&quot;';
        default:
          return '&#39;';
      }
    });
  }

  function formatTime(value) {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value || '');
    const pad = (num) => String(num).padStart(2, '0');
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  function loadPrefs() {
    try {
      const raw = localStorage.getItem(PREF_KEY);
      return raw ? JSON.parse(raw) : {};
    } catch (err) {
      return {};
    }
  }

  function savePrefs() {
    try {
      localStorage.setItem(PREF_KEY, JSON.stringify({ collapsed: [...collapsed] }));
    } catch (err) {
      /* 隐私模式下忽略 */
    }
  }

  async function api(method, url, body) {
    const options = { method };
    if (body !== undefined) {
      options.headers = { 'Content-Type': 'application/json' };
      options.body = JSON.stringify(body);
    }
    const response = await fetch(url, options);
    if (response.status === 204) return null;
    const text = await response.text();
    let data = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch (err) {
        data = null;
      }
    }
    if (!response.ok) {
      const detail = data && typeof data.detail === 'string' ? data.detail : `请求失败（${response.status}）`;
      throw new Error(detail);
    }
    return data;
  }

  function safe(fn) {
    return async (...args) => {
      try {
        await fn(...args);
      } catch (err) {
        toast(err && err.message ? err.message : '操作失败', 'error');
      }
    };
  }

  let toastTimer = null;
  function toast(message, kind) {
    const el = $('#toast');
    el.textContent = message;
    el.className = kind === 'error' ? 'toast is-error' : 'toast';
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.hidden = true;
    }, 2600);
  }

  /* ------------------------------------------------------------ 浏览器朗读 */

  const synth = window.speechSynthesis;
  let currentBtn = null;

  const tts = {
    voice: null,
    supported: Boolean(synth),

    pickVoice() {
      if (!synth) return;
      const voices = synth.getVoices();
      if (!voices.length) return;
      const english = voices.filter((voice) => /^en([-_]|$)/i.test(voice.lang));
      const us = english.filter((voice) => /^en[-_]US$/i.test(voice.lang));
      this.voice =
        us.find((voice) => /female|samantha|aria|jenny|zira|google us/i.test(voice.name)) ||
        us[0] ||
        english[0] ||
        null;
    },

    speak(text, button) {
      if (!synth) {
        toast('当前浏览器不支持语音朗读，请更换浏览器试试', 'error');
        return;
      }
      if (!text) return;
      synth.cancel();
      if (currentBtn) currentBtn.classList.remove('is-speaking');
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = 'en-US';
      utterance.rate = 0.9;
      utterance.pitch = 1;
      if (this.voice) utterance.voice = this.voice;
      if (button) {
        button.classList.add('is-speaking');
        currentBtn = button;
      }
      const startedAt = Date.now();
      let cleared = false;
      const clear = () => {
        if (cleared) return;
        cleared = true;
        // 至少保持 600ms 的高亮，避免语音报错时按钮毫无反馈
        const delay = Math.max(0, 600 - (Date.now() - startedAt));
        setTimeout(() => {
          if (button) button.classList.remove('is-speaking');
          if (currentBtn === button) currentBtn = null;
        }, delay);
      };
      utterance.onend = clear;
      utterance.onerror = (event) => {
        clear();
        const error = event && event.error;
        if (error && error !== 'canceled' && error !== 'interrupted') {
          toast('这个设备上没有可用的英语语音', 'error');
        }
      };
      synth.speak(utterance);
    },
  };

  if (synth) {
    tts.pickVoice();
    if (typeof synth.addEventListener === 'function') {
      synth.addEventListener('voiceschanged', () => tts.pickVoice());
    } else {
      synth.onvoiceschanged = () => tts.pickVoice();
    }
  }

  /* ------------------------------------------------------------ 导航树渲染 */

  function isVisible(page) {
    if (state.filter === 'favorite' && !page.favorite) return false;
    if (state.matchIds && !state.matchIds.includes(page.id)) return false;
    return true;
  }

  function renderNav() {
    const tree = $('#nav-tree');
    const visiblePages = state.pages.filter(isVisible);
    const forceOpen = state.matchIds !== null;
    const rootFolders = state.folders.filter((folder) => !folder.parent_id);
    const fragment = document.createDocumentFragment();

    rootFolders.forEach((folder) => {
      const childFolders = state.folders.filter((item) => item.parent_id === folder.id);
      const directPages = visiblePages.filter((page) => page.folder_id === folder.id);
      const nestedPages = childFolders.flatMap((child) => visiblePages.filter((page) => page.folder_id === child.id));
      const total = directPages.length + nestedPages.length;
      if (forceOpen && total === 0) return;

      const open = forceOpen || !collapsed.has(folder.id);
      fragment.appendChild(renderFolderRow(folder, total, open, 0));
      if (!open) return;

      childFolders.forEach((child) => {
        const childPages = visiblePages.filter((page) => page.folder_id === child.id);
        if (forceOpen && childPages.length === 0) return;
        fragment.appendChild(renderFolderRow(child, childPages.length, true, 1));
        childPages.forEach((page) => fragment.appendChild(renderPageRow(page, 2)));
      });
      directPages.forEach((page) => fragment.appendChild(renderPageRow(page, 1)));
    });

    visiblePages
      .filter((page) => !page.folder_id)
      .forEach((page) => fragment.appendChild(renderPageRow(page, 0)));

    tree.innerHTML = '';
    if (!fragment.childNodes.length) {
      const text = state.matchIds !== null
        ? '没有匹配的朗读页'
        : state.filter === 'favorite'
          ? '还没有收藏的朗读页'
          : '还没有朗读页。向 Agent 投喂图片或文档即可生成。';
      tree.innerHTML = `<p class="nav-empty">${escapeHtml(text)}</p>`;
      return;
    }
    tree.appendChild(fragment);
  }

  function renderFolderRow(folder, count, open, depth) {
    const row = document.createElement('div');
    row.className = 'nav-row nav-folder';
    row.dataset.folderId = folder.id;
    row.style.setProperty('--depth', String(depth));
    row.innerHTML = `
      <button class="row-toggle" type="button" aria-label="展开或收起">${open ? '▾' : '▸'}</button>
      <span class="row-label">${escapeHtml(folder.name)}</span>
      <span class="row-count">${count}</span>
      <button class="row-more" type="button" aria-label="文件夹操作">⋯</button>
    `;
    row.querySelector('.row-toggle').addEventListener('click', (event) => {
      event.stopPropagation();
      toggleFolder(folder.id);
    });
    row.querySelector('.row-more').addEventListener('click', (event) => {
      event.stopPropagation();
      openFolderMenu(event.currentTarget, folder);
    });
    row.addEventListener('click', () => toggleFolder(folder.id));
    return row;
  }

  function renderPageRow(page, depth) {
    const row = document.createElement('div');
    row.className = 'nav-row nav-page';
    row.dataset.pageId = page.id;
    row.style.setProperty('--depth', String(depth));
    row.classList.toggle('is-active', Boolean(state.currentPage && state.currentPage.id === page.id));
    row.innerHTML = `
      <span class="drag-handle" title="拖动排序">⠿</span>
      <span class="row-label" role="button" tabindex="0">${escapeHtml(page.title)}</span>
      ${page.favorite ? '<span class="row-star">★</span>' : ''}
      <button class="row-more" type="button" aria-label="朗读页操作">⋯</button>
    `;
    row.addEventListener('click', (event) => {
      if (event.target.closest('.row-more, .drag-handle')) return;
      gotoPage(page.id);
    });
    const label = row.querySelector('.row-label');
    label.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        gotoPage(page.id);
      }
    });
    row.querySelector('.row-more').addEventListener('click', (event) => {
      event.stopPropagation();
      openPageMenu(event.currentTarget, page);
    });
    row.querySelector('.drag-handle').addEventListener('pointerdown', onHandleDown);
    return row;
  }

  function renderFoot() {
    const total = state.pages.length;
    $('#sidebar-foot').textContent = `共 ${total} 个朗读页`;
  }

  function toggleFolder(folderId) {
    if (collapsed.has(folderId)) collapsed.delete(folderId);
    else collapsed.add(folderId);
    savePrefs();
    renderNav();
  }

  /* ------------------------------------------------------------ 内容区渲染 */

  function renderContent() {
    const container = $('#content');
    const page = state.currentPage;
    if (!page) {
      container.innerHTML = emptyState();
      return;
    }
    const sections = (page.sections || [])
      .map((section) => {
        const items = (section.items || []).map(itemHtml).join('');
        const title = section.title
          ? `<h2 class="section-title">${escapeHtml(section.title)}</h2>`
          : '';
        return `<section class="section">${title}<ul class="item-list">${items}</ul></section>`;
      })
      .join('');
    container.innerHTML = `
      <div class="page-head">
        <h2 class="page-title">${escapeHtml(page.title)}</h2>
        <div class="page-meta">${metaHtml(page)}</div>
      </div>
      ${sections || '<p class="nav-empty">这个朗读页还没有内容。</p>'}
    `;
  }

  function emptyState() {
    if (!state.pages.length) {
      return `
        <div class="empty">
          <div class="empty-icon">📖</div>
          <h2>还没有朗读页</h2>
          <p>向 Agent 投喂图片、PDF 或 Word 文档，<br />系统会生成一个可以点读的朗读页。</p>
        </div>`;
    }
    return `
      <div class="empty">
        <div class="empty-icon">🔊</div>
        <h2>选择左侧的朗读页</h2>
        <p>点击任意单词、短语或句子旁的喇叭按钮，<br />就能听到英语发音。</p>
      </div>`;
  }

  function metaHtml(page) {
    const parts = [];
    if (page.created_at) parts.push(`<span>创建于 ${escapeHtml(formatTime(page.created_at))}</span>`);
    const count = (page.sections || []).reduce((sum, section) => sum + (section.items || []).length, 0);
    parts.push(`<span>${count} 个朗读条目</span>`);
    if (page.favorite) parts.push('<span>★ 已收藏</span>');
    const files = page.source_files || [];
    if (files.length) parts.push(`<span>来源：${escapeHtml(files.join('、'))}</span>`);
    return parts.join('');
  }

  function itemHtml(item) {
    const type = TYPE_LABELS[item.type] ? item.type : 'word';
    const phonetic = item.phonetic ? `<span class="item-phonetic">${escapeHtml(item.phonetic)}</span>` : '';
    const translation = item.translation
      ? `<div class="item-translation">${escapeHtml(item.translation)}</div>`
      : '';
    return `
      <li class="item${type === 'sentence' ? ' is-sentence' : ''}">
        <span class="badge" data-type="${type}">${TYPE_LABELS[type]}</span>
        <div class="item-body">
          <div class="item-line">
            <span class="item-text">${escapeHtml(item.text)}</span>
            ${phonetic}
          </div>
          ${translation}
        </div>
        <button class="speak-btn" type="button" data-speak="${escapeHtml(item.text)}" aria-label="朗读 ${escapeHtml(item.text)}">
          ${SPEAKER_ICON}
        </button>
      </li>`;
  }

  /* ------------------------------------------------------------ 页面切换 */

  function parseHash() {
    const raw = location.hash.replace(/^#/, '');
    if (!raw) return null;
    try {
      return decodeURIComponent(raw);
    } catch (err) {
      return raw;
    }
  }

  function gotoPage(pageId) {
    const hash = `#${encodeURIComponent(pageId)}`;
    if (location.hash === hash) loadPage(pageId);
    else location.hash = hash;
  }

  async function loadPage(pageId) {
    try {
      const page = await api('GET', `/api/pages/${encodeURIComponent(pageId)}`);
      state.currentPage = page;
      renderNav();
      renderContent();
      $('#content').scrollTop = 0;
      closeSidebar();
    } catch (err) {
      state.currentPage = null;
      renderNav();
      renderContent();
      toast(err && err.message ? err.message : '朗读页加载失败', 'error');
      history.replaceState(null, '', location.pathname);
    }
  }

  async function reloadState() {
    const data = await api('GET', '/api/state');
    state.folders = data.folders || [];
    state.pages = data.pages || [];
    state.lastSignature = JSON.stringify({ folders: state.folders, pages: state.pages });
    renderNav();
    renderFoot();
  }

  /* ------------------------------------------------------------ 菜单与弹窗 */

  function hideMenu() {
    const menu = $('#menu');
    menu.hidden = true;
    menu.innerHTML = '';
  }

  function showMenu(anchor, items) {
    const menu = $('#menu');
    menu.innerHTML = '';
    items.forEach((item) => {
      if (item.separator) {
        const line = document.createElement('div');
        line.className = 'menu-separator';
        menu.appendChild(line);
        return;
      }
      const button = document.createElement('button');
      button.type = 'button';
      button.className = item.danger ? 'menu-item is-danger' : 'menu-item';
      button.textContent = item.label;
      button.addEventListener('click', () => {
        hideMenu();
        item.action();
      });
      menu.appendChild(button);
    });

    menu.hidden = false;
    const rect = anchor.getBoundingClientRect();
    const width = menu.offsetWidth;
    const height = menu.offsetHeight;
    const left = Math.max(12, Math.min(rect.left, window.innerWidth - width - 12));
    let top = rect.bottom + 6;
    if (top + height > window.innerHeight - 12) top = Math.max(12, rect.top - height - 6);
    menu.style.left = `${left}px`;
    menu.style.top = `${top}px`;
  }

  function openDialog(html, collect) {
    return new Promise((resolve) => {
      const dialog = $('#modal');
      dialog.innerHTML = html;
      let settled = false;
      let onCancel = null;
      const finish = (value) => {
        if (settled) return;
        settled = true;
        if (onCancel) dialog.removeEventListener('cancel', onCancel);
        dialog.close();
        dialog.innerHTML = '';
        resolve(value);
      };
      onCancel = (event) => {
        event.preventDefault();
        finish(undefined);
      };
      dialog.addEventListener('cancel', onCancel);

      const form = dialog.querySelector('form');
      const cancelButton = form.querySelector('[data-role="cancel"]');
      if (cancelButton) cancelButton.addEventListener('click', () => finish(undefined));
      form.addEventListener('submit', (event) => {
        event.preventDefault();
        const value = collect(form);
        if (value === false) return;
        finish(value);
      });

      dialog.showModal();
      const input = form.querySelector('input, select, textarea');
      if (input) {
        input.focus();
        if (typeof input.select === 'function' && input.tagName === 'INPUT') input.select();
      }
    });
  }

  function promptText({ title, label, value = '', confirmText = '保存', maxLength = 120 }) {
    const html = `
      <form method="dialog" class="modal-form">
        <h2 class="modal-title">${escapeHtml(title)}</h2>
        <label class="field">
          <span class="field-label">${escapeHtml(label)}</span>
          <input class="field-input" type="text" name="value" maxlength="${maxLength}" value="${escapeHtml(value)}" />
        </label>
        <div class="modal-actions">
          <button type="button" class="btn btn-ghost" data-role="cancel">取消</button>
          <button type="submit" class="btn btn-primary">${escapeHtml(confirmText)}</button>
        </div>
      </form>`;
    return openDialog(html, (form) => {
      const field = form.querySelector('input');
      const text = field.value.trim();
      if (!text) {
        field.classList.add('is-invalid');
        field.focus();
        return false;
      }
      return text;
    });
  }

  function confirmAction({ title, message, confirmText = '确定', danger = false }) {
    const html = `
      <form method="dialog" class="modal-form">
        <h2 class="modal-title">${escapeHtml(title)}</h2>
        <p class="modal-message">${escapeHtml(message)}</p>
        <div class="modal-actions">
          <button type="button" class="btn btn-ghost" data-role="cancel">取消</button>
          <button type="submit" class="btn ${danger ? 'btn-danger' : 'btn-primary'}">${escapeHtml(confirmText)}</button>
        </div>
      </form>`;
    return openDialog(html, () => true);
  }

  function promptFolder({ title, currentFolderId }) {
    const options = state.folders
      .map((folder) => {
        const prefix = folder.parent_id ? '└ ' : '';
        const selected = folder.id === currentFolderId ? ' selected' : '';
        return `<option value="${escapeHtml(folder.id)}"${selected}>${escapeHtml(prefix + folder.name)}</option>`;
      })
      .join('');
    const html = `
      <form method="dialog" class="modal-form">
        <h2 class="modal-title">${escapeHtml(title)}</h2>
        <label class="field">
          <span class="field-label">目标文件夹</span>
          <select class="field-select" name="folder">
            <option value=""${currentFolderId ? '' : ' selected'}>不放入文件夹（顶层）</option>
            ${options}
          </select>
        </label>
        <div class="modal-actions">
          <button type="button" class="btn btn-ghost" data-role="cancel">取消</button>
          <button type="submit" class="btn btn-primary">移动</button>
        </div>
      </form>`;
    return openDialog(html, (form) => form.querySelector('select').value || null);
  }

  function openPageMenu(anchor, page) {
    showMenu(anchor, [
      { label: '重命名', action: safe(() => actions.renamePage(page)) },
      {
        label: page.favorite ? '取消收藏' : '收藏',
        action: safe(() => actions.favoritePage(page)),
      },
      { label: '移动到文件夹', action: safe(() => actions.movePage(page)) },
      { separator: true },
      { label: '删除朗读页', danger: true, action: safe(() => actions.deletePage(page)) },
    ]);
  }

  function openFolderMenu(anchor, folder) {
    const items = [{ label: '重命名文件夹', action: safe(() => actions.createOrRenameFolder(folder)) }];
    if (!folder.parent_id) {
      items.push({ label: '新建子文件夹', action: safe(() => actions.createFolder(folder.id)) });
    }
    items.push({ separator: true });
    items.push({ label: '删除文件夹', danger: true, action: safe(() => actions.deleteFolder(folder)) });
    showMenu(anchor, items);
  }

  /* ------------------------------------------------------------ 业务操作 */

  const actions = {
    async createFolder(parentId = null) {
      const name = await promptText({
        title: parentId ? '新建子文件夹' : '新建文件夹',
        label: '文件夹名称',
        confirmText: '创建',
        maxLength: 60,
      });
      if (!name) return;
      await api('POST', '/api/folders', { name, parent_id: parentId });
      if (parentId) {
        collapsed.delete(parentId);
        savePrefs();
      }
      await reloadState();
      toast('文件夹已创建');
    },

    async createOrRenameFolder(folder) {
      const name = await promptText({
        title: '重命名文件夹',
        label: '文件夹名称',
        value: folder.name,
        maxLength: 60,
      });
      if (!name || name === folder.name) return;
      await api('PATCH', `/api/folders/${encodeURIComponent(folder.id)}`, { name });
      await reloadState();
    },

    async deleteFolder(folder) {
      const pages = state.pages.filter((page) => page.folder_id === folder.id).length;
      const children = state.folders.filter((item) => item.parent_id === folder.id).length;
      const affected = pages + children;
      const message = affected
        ? `删除后，其中的 ${affected} 项内容会移动到上一级，朗读页不会被删除。`
        : '删除后不可恢复。';
      const confirmed = await confirmAction({
        title: `删除文件夹「${folder.name}」`,
        message,
        confirmText: '删除',
        danger: true,
      });
      if (!confirmed) return;
      await api('DELETE', `/api/folders/${encodeURIComponent(folder.id)}`);
      await reloadState();
      if (state.currentPage) {
        const fresh = state.pages.find((page) => page.id === state.currentPage.id);
        if (fresh) state.currentPage.folder_id = fresh.folder_id;
      }
      toast('文件夹已删除');
    },

    async renamePage(page) {
      const title = await promptText({
        title: '重命名朗读页',
        label: '页面名称',
        value: page.title,
      });
      if (!title || title === page.title) return;
      const updated = await api('PATCH', `/api/pages/${encodeURIComponent(page.id)}`, { title });
      if (state.currentPage && state.currentPage.id === page.id) {
        state.currentPage.title = updated.title;
        renderContent();
      }
      await reloadState();
    },

    async favoritePage(page) {
      await api('PATCH', `/api/pages/${encodeURIComponent(page.id)}`, { favorite: !page.favorite });
      await reloadState();
      if (state.currentPage && state.currentPage.id === page.id) {
        state.currentPage.favorite = !page.favorite;
        renderContent();
      }
    },

    async movePage(page) {
      const folderId = await promptFolder({ title: `移动「${page.title}」`, currentFolderId: page.folder_id });
      if (folderId === undefined) return;
      if ((page.folder_id || null) === folderId) return;
      await api('PATCH', `/api/pages/${encodeURIComponent(page.id)}`, { folder_id: folderId });
      await reorderWithinFolder(page.id, folderId);
      await reloadState();
      if (state.currentPage && state.currentPage.id === page.id) {
        state.currentPage.folder_id = folderId;
      }
    },

    async deletePage(page) {
      const confirmed = await confirmAction({
        title: `删除朗读页「${page.title}」`,
        message: '删除后不可恢复，确定继续吗？',
        confirmText: '删除',
        danger: true,
      });
      if (!confirmed) return;
      await api('DELETE', `/api/pages/${encodeURIComponent(page.id)}`);
      if (state.currentPage && state.currentPage.id === page.id) {
        state.currentPage = null;
        renderContent();
        history.replaceState(null, '', location.pathname);
      }
      await reloadState();
      toast('朗读页已删除');
    },
  };

  async function reorderWithinFolder(pageId, folderId) {
    const ids = state.pages.map((page) => page.id).filter((id) => id !== pageId);
    const siblings = state.pages.filter(
      (page) => page.id !== pageId && (page.folder_id || null) === (folderId || null),
    );
    let index = ids.length;
    if (siblings.length) {
      const lastId = siblings[siblings.length - 1].id;
      index = ids.indexOf(lastId) + 1;
    }
    ids.splice(Math.max(0, index), 0, pageId);
    await api('POST', '/api/pages/order', { ids });
  }

  /* ------------------------------------------------------------ 拖动排序 */

  const drag = {
    pointerId: null,
    active: false,
    pageId: null,
    row: null,
    startX: 0,
    startY: 0,
    target: null,
  };

  function onHandleDown(event) {
    if (event.pointerType === 'mouse' && event.button !== 0) return;
    const row = event.currentTarget.closest('.nav-page');
    if (!row) return;
    event.preventDefault();
    drag.pointerId = event.pointerId;
    drag.active = false;
    drag.pageId = row.dataset.pageId;
    drag.row = row;
    drag.startX = event.clientX;
    drag.startY = event.clientY;
    drag.target = null;
    window.addEventListener('pointermove', onDragMove);
    window.addEventListener('pointerup', onDragEnd);
    window.addEventListener('pointercancel', onDragEnd);
  }

  function onDragMove(event) {
    if (event.pointerId !== drag.pointerId) return;
    if (!drag.active) {
      const distance = Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY);
      if (distance < 8) return;
      drag.active = true;
      if (drag.row) drag.row.classList.add('dragging');
      document.body.classList.add('is-dragging');
    }
    event.preventDefault();
    updateDropTarget(event.clientX, event.clientY);
  }

  function clearDropMarks() {
    document.querySelectorAll('.drop-before, .drop-after, .drop-into').forEach((row) => {
      row.classList.remove('drop-before', 'drop-after', 'drop-into');
    });
  }

  function updateDropTarget(x, y) {
    clearDropMarks();
    drag.target = null;
    const element = document.elementFromPoint(x, y);
    if (!element) return;

    const folderRow = element.closest('.nav-folder');
    if (folderRow && folderRow.dataset.folderId) {
      folderRow.classList.add('drop-into');
      drag.target = { kind: 'folder', folderId: folderRow.dataset.folderId };
      return;
    }

    const pageRow = element.closest('.nav-page');
    if (pageRow && pageRow.dataset.pageId !== drag.pageId) {
      const rect = pageRow.getBoundingClientRect();
      const after = y > rect.top + rect.height / 2;
      pageRow.classList.add(after ? 'drop-after' : 'drop-before');
      drag.target = { kind: 'page', pageId: pageRow.dataset.pageId, after };
    }
  }

  async function onDragEnd(event) {
    if (event && drag.pointerId !== null && event.pointerId !== drag.pointerId) return;
    window.removeEventListener('pointermove', onDragMove);
    window.removeEventListener('pointerup', onDragEnd);
    window.removeEventListener('pointercancel', onDragEnd);

    const wasActive = drag.active;
    const target = drag.target;
    const pageId = drag.pageId;
    if (drag.row) drag.row.classList.remove('dragging');
    document.body.classList.remove('is-dragging');
    clearDropMarks();
    drag.active = false;
    drag.pageId = null;
    drag.row = null;
    drag.pointerId = null;
    drag.target = null;

    if (!wasActive || !target || !pageId) return;
    try {
      if (target.kind === 'folder') {
        await dropIntoFolder(pageId, target.folderId);
      } else {
        await dropNextToPage(pageId, target.pageId, target.after);
      }
    } catch (err) {
      toast(err && err.message ? err.message : '排序失败', 'error');
    }
  }

  async function dropIntoFolder(pageId, folderId) {
    const page = state.pages.find((item) => item.id === pageId);
    if (!page || (page.folder_id || null) === (folderId || null)) return;
    await api('PATCH', `/api/pages/${encodeURIComponent(pageId)}`, { folder_id: folderId });
    await reorderWithinFolder(pageId, folderId);
    await reloadState();
    if (state.currentPage && state.currentPage.id === pageId) {
      state.currentPage.folder_id = folderId;
    }
  }

  async function dropNextToPage(pageId, targetId, after) {
    const page = state.pages.find((item) => item.id === pageId);
    const target = state.pages.find((item) => item.id === targetId);
    if (!page || !target) return;

    if ((page.folder_id || null) !== (target.folder_id || null)) {
      await api('PATCH', `/api/pages/${encodeURIComponent(pageId)}`, {
        folder_id: target.folder_id || null,
      });
    }

    const ids = state.pages.map((item) => item.id).filter((id) => id !== pageId);
    const index = ids.indexOf(targetId);
    if (index === -1) return;
    ids.splice(after ? index + 1 : index, 0, pageId);
    await api('POST', '/api/pages/order', { ids });
    await reloadState();
    if (state.currentPage && state.currentPage.id === pageId) {
      state.currentPage.folder_id = target.folder_id || null;
    }
  }

  /* ------------------------------------------------------------ 事件绑定 */

  function openSidebar() {
    document.body.classList.add('sidebar-open');
  }

  function closeSidebar() {
    document.body.classList.remove('sidebar-open');
  }

  function bindEvents() {
    $('#menu-btn').addEventListener('click', () => {
      document.body.classList.toggle('sidebar-open');
    });
    $('#sidebar-backdrop').addEventListener('click', closeSidebar);

    $('#refresh-btn').addEventListener('click', safe(async () => {
      await reloadState();
      if (state.currentPage) {
        const exists = state.pages.some((page) => page.id === state.currentPage.id);
        if (!exists) {
          state.currentPage = null;
          renderContent();
          history.replaceState(null, '', location.pathname);
        }
      }
      toast('列表已刷新');
    }));

    $('#new-folder-btn').addEventListener('click', safe(() => actions.createFolder(null)));

    $('#nav-filters').addEventListener('click', (event) => {
      const chip = event.target.closest('.chip');
      if (!chip) return;
      state.filter = chip.dataset.filter === 'favorite' ? 'favorite' : 'all';
      document.querySelectorAll('#nav-filters .chip').forEach((item) => {
        item.classList.toggle('is-active', item.dataset.filter === state.filter);
      });
      renderNav();
    });

    let searchTimer = null;
    $('#search-input').addEventListener('input', (event) => {
      const value = event.target.value.trim();
      clearTimeout(searchTimer);
      searchTimer = setTimeout(safe(async () => {
        state.query = value;
        if (!value) {
          state.matchIds = null;
          renderNav();
          return;
        }
        const data = await api('GET', `/api/search?q=${encodeURIComponent(value)}`);
        state.matchIds = data.ids || [];
        renderNav();
      }), 220);
    });

    $('#content').addEventListener('click', (event) => {
      const button = event.target.closest('.speak-btn');
      if (!button) return;
      tts.speak(button.dataset.speak, button);
    });

    document.addEventListener('pointerdown', (event) => {
      const menu = $('#menu');
      if (!menu.hidden && !menu.contains(event.target)) hideMenu();
    });
    window.addEventListener('resize', hideMenu);
    window.addEventListener('blur', hideMenu);

    window.addEventListener('hashchange', () => {
      const pageId = parseHash();
      if (pageId) loadPage(pageId);
      else {
        state.currentPage = null;
        renderNav();
        renderContent();
      }
    });
  }

  async function silentRefresh() {
    if (document.visibilityState !== 'visible') return;
    try {
      const data = await api('GET', '/api/state');
      const signature = JSON.stringify({ folders: data.folders || [], pages: data.pages || [] });
      if (signature === state.lastSignature) return;
      state.folders = data.folders || [];
      state.pages = data.pages || [];
      state.lastSignature = signature;
      renderNav();
      renderFoot();
      if (state.currentPage && !state.pages.some((page) => page.id === state.currentPage.id)) {
        state.currentPage = null;
        renderContent();
        history.replaceState(null, '', location.pathname);
      }
    } catch (err) {
      /* 轮询失败静默处理，等待下次重试 */
    }
  }

  async function init() {
    bindEvents();
    try {
      await reloadState();
    } catch (err) {
      toast(err && err.message ? err.message : '无法连接本地服务', 'error');
    }
    const pageId = parseHash();
    if (pageId) await loadPage(pageId);
    else renderContent();
    setInterval(silentRefresh, POLL_INTERVAL);
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') silentRefresh();
    });
  }

  init();
})();
