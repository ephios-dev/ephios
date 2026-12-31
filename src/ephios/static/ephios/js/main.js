function handleForms(elem) {
    // Configure the subtree specified by the root elem (jquery object) for use
    // with the various JS libs
    elem.find('[data-bs-toggle="tooltip"]').tooltip();

    // https://getbootstrap.com/docs/5.0/components/popovers/
    elem.find('[data-bs-toggle="popover"]').each((idx, el) => {
        new bootstrap.Popover(el, {
            html: true,
            content: function () {
                return $("html").find(el.getAttribute("data-bs-content-ref")).html();
            },
            title: function () {
                return $("html").find(el.getAttribute("data-bs-title-ref")).html();
            }
        });
    });

    elem.find(".django-select2").djangoSelect2({
        theme: "bootstrap-5"
    });
    elem.find("[data-formset]").formset({
        animateForms: true,
        reorderMode: 'dom',
    }).on("prepareNewFormFragment", "[data-formset-form]", function (event) {
        // Handle any forms that were added to the template with this custom event and
        // not 'formAdded' as that would be called after animation leading to
        // the slideDown animation not using the correct height
        handleForms($(event.target));
    });
    elem.find(".action-navigate-back").click(function () {
        window.history.back();
    });
    elem.find(".select-auto-width").each((index, select) => {
        // https://stackoverflow.com/a/49693251/4837975
        select.addEventListener('change', function () {
            const span = document.createElement('span');
            const option = select.options[select.selectedIndex];
            if (option) {
                span.textContent = option.textContent;
                const optionStyles = getComputedStyle(option);
                span.style.fontFamily = optionStyles.fontFamily;
                span.style.fontStyle = optionStyles.fontStyle;
                span.style.fontWeight = optionStyles.fontWeight;
                span.style.fontSize = optionStyles.fontSize;
            }
            document.body.appendChild(span);
            select.style.width = `${span.offsetWidth + 45}px`;
            document.body.removeChild(span);
        });
        // Trigger for the first time
        select.dispatchEvent(new Event('change'));
    });
    elem.find("[data-ajax-replace-select]").each((index, div) => {
        /*
         * In a htmx style, use "data-ajax-replace-url" on a div to have the content be replaced
         * by the content returned. The div's inner html will be replaced with the fetched html
         * and handleForms will be called on the new content.
         * The url should contain "SELECT_VALUE" which will be replaced with the value of the select input.
         */
        const select = document.getElementById(div.getAttribute("data-ajax-replace-select"));
        const fetchAndReplace = () => {
            const url = div.getAttribute("data-ajax-replace-url").replace("SELECT_VALUE", select.value);
            fetch(url).then(response => response.text()).then(html => {
                // store every form input value to restore it after replacing the form
                const oldFormInputs = div.querySelectorAll("input, select, textarea");
                const formValues = {};
                oldFormInputs.forEach(input => {
                        // avoid hidden inputs as that might interfere with csrf/formset management
                        // beware of selects not having a type attribute
                        if (input.type !== "hidden") {
                            // TODO breaks with select2?!
                            formValues[input.name] = input.value;
                        }
                    }
                );
                div.innerHTML = html;
                const newFormInputs = div.querySelectorAll("input, select, textarea");
                newFormInputs.forEach(input => {
                    if (formValues[input.name]) {
                        input.value = formValues[input.name];
                    }
                });
                handleForms($(div));
            });
        };
        select.addEventListener("change", fetchAndReplace);
        if (div.innerHTML.trim() === "") {
            fetchAndReplace();
        }
    });
}

$(document).ready(function () {
    // Configure all prerendered Forms
    handleForms($(document));

    $('#checkall').change(function () {
        $('.cb-element').prop('checked', this.checked);
    });

    $('.cb-element').change(function () {
        if ($('.cb-element:checked').length === $('.cb-element').length) {
            $('#checkall').prop('checked', true);
            $('#checkall').prop('indeterminate', false);
        } else if ($('.cb-element:checked').length === 0) {
            $('#checkall').prop('checked', false);
            $('#checkall').prop('indeterminate', false);
        } else {
            $('#checkall').prop('checked', true);
            $('#checkall').prop('indeterminate', true);
        }
    });

    // Blur the view when loading a new page as PWA
    // https://stackoverflow.com/a/41749865
    if (navigator.standalone || window.matchMedia('(display-mode: standalone)').matches) {
        $(window).on('beforeunload', function () {
            $('.blur-on-unload').addClass("unloading");
            $('#unloading-spinner').removeClass("d-none");
        });
    }
    // when hitting "back" button in browser, the page is not reloaded so we need to remove the blur manually
    window.addEventListener('pageshow', function (event) {
        $('.blur-on-unload').removeClass("unloading");
        $('#unloading-spinner').addClass("d-none");
    });

    // submit forms marked with data-submit-once only once, e.g. when the button is clicked repeatedly
    document.querySelectorAll("form[data-submit-once]").forEach(form => {
        let submitted = false;
        form.addEventListener("submit", (event) => {
            if (submitted) {
                event.preventDefault();
            }
            submitted = true;
        });
        // the page can be restored as it was when navigating back, so allow submitting again
        window.addEventListener("pageshow", () => {
            submitted = false;
        });
    });

    if ($("body").data("pwa-network") === "offline") {
        // disable all forms and post buttons
        $("form").find("input, [type='submit'], select, textarea").prop("disabled", true);
        // display a warning that the page is outdated
        $("#messages").empty();
        let time = document.querySelector("meta[name='created']").getAttribute('content');
        time = new Date(time).toLocaleString(document.querySelector("html").getAttribute('lang'));
        message(
            "warning",
            gettext("You are currently offline and seeing the content as it was on {time}.").replace("{time}", time)
            + " (" + gettext("experimental") + ")", 0
        );
    }

    // Initialize the service worker
    if ('serviceWorker' in navigator) {
        navigator.serviceWorker.register('/serviceworker.js', {
            scope: '/'
        }).then(function (registration) {
            console.log('ephios: ServiceWorker registration successful with scope: ', registration.scope);
            const logoutLink = document.getElementById("logout-link");
            if (logoutLink) {
                logoutLink.addEventListener("click", (event) => {
                    // We use a new cache for every new user and set of permissions, but for that to be secure
                    // when logging out, that requires loading another ephios page to install a new service worker
                    // --> so on logout, we explicitly tell the serviceworker to clear its cache
                    registration.active.postMessage("logout");
                });
            }
        }, function (err) {
            console.log('ephios: ServiceWorker registration failed: ', err);
        });
    }

    // Get reference to android (installable) prompt offcanvas
    const pwaAndroidOffcanvas = document.getElementById('pwaAndroidOffcanvas');
    const pwaAndroidBsOffcanvas = new bootstrap.Offcanvas('#pwaAndroidOffcanvas')
    pwaAndroidOffcanvas.addEventListener('hide.bs.offcanvas', _ => rememberDismissed("pwaPrompt"));

    // Get reference to apple (non-installable) prompt offcanvas
    const pwaAppleOffcanvas = document.getElementById('pwaAppleOffcanvas');
    const pwaAppleBsOffcanvas = new bootstrap.Offcanvas('#pwaAppleOffcanvas')
    pwaAppleOffcanvas.addEventListener('hide.bs.offcanvas', _ => rememberDismissed("pwaPrompt"));

    // Get reference to notification subscription prompt offcanvas
    const notificationOffcanvas = document.getElementById("notificationOffcanvas");
    const notificationBsOffcanvas = new bootstrap.Offcanvas('#notificationOffcanvas');
    notificationOffcanvas.addEventListener("hide.bs.offcanvas", _ => rememberDismissed("notificationPrompt"))

    let deferredInstallPrompt;

    // The browser fires the beforeinstallprompt event when the PWA can be installed.
    // We need to store the prompt to be able to show the install button later on.
    // We show the prompt to the user if they did not decline in the last month and are logged in
    window.addEventListener('beforeinstallprompt', (e) => {
      e.preventDefault();
      deferredInstallPrompt = e;
      if (!getCookie("pwaPrompt") && document.body.dataset.userIsAuthenticated === "True") {
          pwaAndroidBsOffcanvas.show();
      }
    });

    // When the user clicks on the install button in our PWA install prompt, we can used the saved prompt
    // from the browser event to actually trigger the installation
    const buttonInstall = document.getElementById("pwaInstall");
    buttonInstall.addEventListener('click', async () => {
      deferredInstallPrompt.prompt();
      await deferredInstallPrompt.userChoice;
      pwaAndroidBsOffcanvas.hide();
      deferredInstallPrompt = null;
    });

    // iOS does not support programmatic installation, so we show an offcanvas with instructions instead
    if (/iPad|iPhone|iPod/.test(navigator.userAgent) && !getCookie("pwaPrompt") && document.body.dataset.userIsAuthenticated === "True") {
        pwaAppleBsOffcanvas.show();
    }

    setTimeout(() => {
        // Only show this prompt inside of the PWA (with display-mode: standalone) for logged in user that did not decline in the last month
        // isPushEnabled is set by webpush.js from django-webpush
        if ((window.matchMedia('(display-mode: standalone)').matches || navigator.standalone) && typeof isPushEnabled !== undefined && !isPushEnabled && !getCookie("notificationPrompt")) {
            document.getElementById("webpush-subscribe-button")
              .addEventListener("click", _ => notificationBsOffcanvas.hide())
            notificationBsOffcanvas.show();
        }
    }, 2000); // isPushEnabled is only set to true after a request to the backend, so it takes some time

})

function rememberDismissed(key) {
    const date = new Date();
    date.setDate(date.getDate() + 30);
    document.cookie = key + "=hidden;expires=" + date.toUTCString();
}

function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            // Does this cookie string begin with the name we want?
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

function message(cls, message, timeout) {
    html = '<div class="alert alert-' + cls + ' alert-dismissible show" role="alert">' + message + `
            <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
        </div>`;
    $("#messages").append(html);
}