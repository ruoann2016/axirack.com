/* Axirack — site JS (vanilla, no dependencies)
   Handles: mobile nav, RFQ quote modal, mailto/WhatsApp form submission. */
(function () {
  "use strict";

  /* Forminit (formerly Getform) Form ID. Leave "" to keep the original mailto
     fallback untouched; fill in the ID from Forminit Public mode to enable AJAX
     delivery to info@axirack.com. Never put an API secret or SMTP password here. */
  var FORMINIT_FORM_ID = "wu31t36akzo";
  var FORMINIT_DEBOUNCE_MS = 4000; // Public mode rate limit: 1 request / 5s per IP

  /* ---------- mobile nav ---------- */
  var toggle = document.querySelector(".nav-toggle");
  var nav = document.getElementById("site-nav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }
  // On mobile, first tap on a dropdown parent opens the submenu instead of navigating.
  document.querySelectorAll(".has-sub > a").forEach(function (a) {
    a.addEventListener("click", function (e) {
      if (window.innerWidth <= 960) {
        var li = a.parentElement;
        if (!li.classList.contains("sub-open")) {
          e.preventDefault();
          li.classList.add("sub-open");
        }
      }
    });
  });

  /* ---------- quote modal ---------- */
  var modal = document.getElementById("quote-modal");

  function openModal(model) {
    if (!modal) return;
    var form = modal.querySelector("form");
    var success = form.querySelector(".form-success");
    form.hidden = false;
    if (success) success.hidden = true;
    var models = form.querySelector('[name="models"]');
    if (models && model) models.value = model;
    modal.hidden = false;
    document.body.style.overflow = "hidden";
    var first = form.querySelector("input:not(.hp)[name='name']");
    if (first) first.focus();
  }
  function closeModal() {
    if (!modal) return;
    modal.hidden = true;
    document.body.style.overflow = "";
  }
  document.querySelectorAll("[data-quote]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      openModal(btn.getAttribute("data-quote") || "");
    });
  });
  if (modal) {
    modal.addEventListener("click", function (e) {
      if (e.target === modal || e.target.closest("[data-close]")) closeModal();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !modal.hidden) closeModal();
    });
  }

  /* ---------- RFQ forms (modal + contact page) ---------- */
  function fill(tpl, data) {
    return tpl.replace(/\{(\w+)\}/g, function (_, key) {
      return data[key] !== undefined ? data[key] : "";
    });
  }

  document.querySelectorAll("form.rfq-form").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();

      // honeypot: silently "succeed" for bots
      if (form.elements.website && form.elements.website.value) {
        form.hidden = true;
        var s = form.querySelector(".form-success");
        if (s) s.hidden = true;
        return;
      }

      var val = function (name) {
        var el = form.elements[name];
        return el ? el.value.trim() : "";
      };
      var data = {
        name: val("name"),
        email: val("email"),
        phone: val("phone") || "—",
        models: val("models") || "general inquiry",
        qty: val("qty") || "—",
        message: val("message") || "—"
      };

      var recipient = form.getAttribute("data-email") || "info@axirack.com";
      var subject = "RFQ: " + data.models;
      var body =
        "Name: " + data.name + "\n" +
        "Email: " + data.email + "\n" +
        "WhatsApp/Phone: " + data.phone + "\n" +
        "Models: " + data.models + "\n" +
        "Quantity: " + data.qty + "\n" +
        "Message: " + data.message + "\n" +
        "----\nSent from: " + location.href;

      var mailto = "mailto:" + recipient +
        "?subject=" + encodeURIComponent(subject) +
        "&body=" + encodeURIComponent(body);

      // WhatsApp fallback link with the same content, localized via data-watext
      var waBtn = form.querySelector("[data-wa-fallback]");
      if (waBtn) {
        var tpl = form.getAttribute("data-watext") || "";
        var text = fill(tpl.replace(/\\n/g, "\n"), data);
        waBtn.href = "https://wa.me/8618300632556?text=" + encodeURIComponent(text);
        waBtn.target = "_blank";
        waBtn.rel = "noopener";
      }

      // Telegram fallback link with the same content
      var tgBtn = form.querySelector("[data-tg-fallback]");
      if (tgBtn) {
        var tgText = fill(tpl.replace(/\\n/g, "\n"), data);
        tgBtn.href = "https://t.me/+8618300632556?text=" + encodeURIComponent(tgText);
        tgBtn.target = "_blank";
        tgBtn.rel = "noopener";
      }

      function showFormError(message) {
        var old = form.querySelector(".form-error");
        if (old && old.parentNode) old.parentNode.removeChild(old);
        var err = document.createElement("div");
        err.className = "form-error";
        err.setAttribute("role", "alert");
        err.innerHTML = "";
        err.appendChild(document.createTextNode(message + " "));
        var mailLink = document.createElement("a");
        mailLink.href = mailto;
        mailLink.textContent = "Email";
        err.appendChild(mailLink);
        err.appendChild(document.createTextNode(" / "));
        if (waBtn) {
          var wl = document.createElement("a");
          wl.href = waBtn.href;
          wl.target = "_blank";
          wl.rel = "noopener";
          wl.textContent = "WhatsApp";
          err.appendChild(wl);
          err.appendChild(document.createTextNode(" / "));
        }
        if (tgBtn) {
          var tl = document.createElement("a");
          tl.href = tgBtn.href;
          tl.target = "_blank";
          tl.rel = "noopener";
          tl.textContent = "Telegram";
          err.appendChild(tl);
        }
        var anchor = form.querySelector('button[type="submit"]');
        if (anchor && anchor.parentNode) anchor.parentNode.insertBefore(err, anchor.nextSibling);
        else form.appendChild(err);
      }

      function localizedError() {
        var lg = (document.documentElement.lang || "en").toLowerCase().slice(0, 2);
        if (lg === "ru") {
          return "Не удалось отправить запрос. Повторите попытку позже или свяжитесь с нами через";
        }
        if (lg === "fa") {
          return "ارسال درخواست ناموفق بود. لطفاً چند لحظه دیگر تلاش کنید یا از طریق";
        }
        return "Could not send your inquiry. Please try again shortly or reach us via";
      }

      function showSuccess() {
        form.hidden = true;
        var success = form.querySelector(".form-success");
        if (success) {
          success.hidden = false;
          if (success.scrollIntoView) success.scrollIntoView({ block: "center" });
        }
      }

      // Public Forminit mode: POST to https://forminit.com/f/{ID}; success is
      // shown ONLY when the backend acknowledges the submission (res.ok).
      if (FORMINIT_FORM_ID) {
        var submitBtn = form.querySelector('button[type="submit"]');
        if (submitBtn && submitBtn.disabled) return;
        if (submitBtn) submitBtn.disabled = true;
        window.setTimeout(function () {
          if (submitBtn) submitBtn.disabled = false;
        }, FORMINIT_DEBOUNCE_MS);

        var existingErr = form.querySelector(".form-error");
        if (existingErr && existingErr.parentNode) existingErr.parentNode.removeChild(existingErr);

        var fd = new FormData();
        fd.append("fi-sender-name", data.name);
        fd.append("fi-sender-email", data.email);
        fd.append("fi-text-phone", data.phone);
        fd.append("fi-text-models", data.models);
        fd.append("fi-text-qty", data.qty);
        fd.append("fi-text-message", data.message + "\n----\nSent from: " + location.href);

        try {
          fetch("https://forminit.com/f/" + FORMINIT_FORM_ID, {
            method: "POST",
            body: fd
          }).then(function (res) {
            if (!res.ok) throw new Error("HTTP " + res.status);
            showSuccess();
          }).catch(function () {
            // Keep the form visible; all fallback channels stay prefilled.
            showFormError(localizedError());
          });
        } catch (err) {
          showFormError(localizedError());
        }
        return;
      }

      // Default / fallback: open the visitor's email client with the pre-filled RFQ
      window.location.href = mailto;

      showSuccess();
    });
  });

  /* ---------- footer year ---------- */
  document.querySelectorAll(".year").forEach(function (el) {
    el.textContent = new Date().getFullYear();
  });

  /* ---------- WeChat copy-to-clipboard (primary contact since v11) ---------- */
  function showToast(text) {
    var old = document.querySelector(".copy-toast");
    if (old) old.parentNode.removeChild(old);
    var el = document.createElement("div");
    el.className = "copy-toast";
    el.setAttribute("role", "status");
    el.textContent = text;
    document.body.appendChild(el);
    window.setTimeout(function () {
      if (el.parentNode) el.parentNode.removeChild(el);
    }, 2600);
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text);
    }
    // fallback for older browsers / non-secure contexts
    return new Promise(function (resolve, reject) {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy") ? resolve() : reject();
      } catch (e) {
        reject(e);
      }
      document.body.removeChild(ta);
    });
  }

  document.querySelectorAll("[data-copy-wechat]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var id = btn.getAttribute("data-wechat-id") || "";
      var label = btn.getAttribute("data-copied-text") || "";
      copyText(id).then(function () {
        showToast(label ? label + " " + id : id);
      }, function () {
        showToast(id);
      });
    });
  });
})();
