def test_classify_scholarships360_category_page_as_listing():
    from application_targets import classify_page

    result = classify_page(
        url="https://scholarships360.org/scholarships/computer-science-scholarships/",
        html="""
        <html>
          <body>
            <h1>Computer Science Scholarships</h1>
            <p>Browse our scholarship list.</p>
            <a href="/scholarships/foo">Scholarship A</a>
            <a href="/scholarships/bar">Scholarship B</a>
            <a href="/scholarships/baz">Scholarship C</a>
          </body>
        </html>
        """,
        source_name="scholarships360",
    )

    assert result["page_kind"] == "listing"
    assert result["is_application_target"] is False


def test_header_login_link_does_not_turn_listing_page_into_login_wall():
    from application_targets import classify_page

    result = classify_page(
        url="https://scholarships360.org/scholarships/computer-science-scholarships/",
        html="""
        <html>
          <body>
            <header>
              <a href="https://app.scholarships360.org/login">Log in</a>
              <a href="https://app.scholarships360.org/apply">Get started</a>
            </header>
            <main>
              <h1>Computer Science Scholarships</h1>
              <p>Browse our scholarship list.</p>
              <a href="/scholarships/foo">Scholarship A</a>
              <a href="/scholarships/bar">Scholarship B</a>
              <a href="/scholarships/baz">Scholarship C</a>
            </main>
          </body>
        </html>
        """,
        source_name="scholarships360",
    )

    assert result["page_kind"] == "listing"
    assert result["is_application_target"] is False


def test_classify_real_login_form_as_login_wall():
    from application_targets import classify_page

    result = classify_page(
        url="https://app.example.org/login",
        html="""
        <html>
          <body>
            <h1>Log in to continue your application</h1>
            <form action="/login">
              <label>Email</label>
              <input type="email" name="email" />
              <label>Password</label>
              <input type="password" name="password" />
              <button type="submit">Log in</button>
            </form>
          </body>
        </html>
        """,
        source_name="example_source",
    )

    assert result["page_kind"] == "login"
    assert result["is_application_target"] is False


def test_search_form_and_apply_banner_do_not_count_as_application_target():
    from application_targets import classify_page

    result = classify_page(
        url="https://scholarships360.org/scholarships/computer-science-scholarships/",
        html="""
        <html>
          <body>
            <form>
              <input type="text" name="header-search" autocomplete="off" />
            </form>
            <a href="/scholarships/skechers-scholarship-program/">
              JUST PUBLISHED: exclusive scholarships. <strong>Apply Now</strong>
            </a>
            <h1>Computer Science Scholarships</h1>
            <p>Browse our scholarship list.</p>
            <a href="/scholarships/foo">Scholarship A</a>
            <a href="/scholarships/bar">Scholarship B</a>
            <a href="/scholarships/baz">Scholarship C</a>
          </body>
        </html>
        """,
        source_name="scholarships360",
    )

    assert result["page_kind"] == "listing"
    assert result["is_application_target"] is False


def test_extract_scholarships360_quick_apply_link_from_detail_page():
    from application_targets import extract_application_link

    result = extract_application_link(
        url="https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/",
        html="""
        <html>
          <body>
            <a href="https://app.scholarships360.org/?scholarship=4fde7f3a-6c5d-48fe-9612-ba9daff8dad0">Get Started</a>
            <a href="https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship">Quick Apply</a>
          </body>
        </html>
        """,
        source_name="scholarships360",
    )

    assert result == "https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship"


def test_extract_application_link_ignores_scholarships360_promo_and_related_apply_links():
    from application_targets import extract_application_link

    result = extract_application_link(
        url="https://scholarships360.org/scholarships/search/minecraft-scholarship/",
        html="""
        <html>
          <body>
            <a href="https://scholarships360.org/scholarships/200000-skechers-scholarship-program/">
              JUST PUBLISHED: $200,000 in exclusive scholarships from the Skechers Foundation! Apply Now
            </a>
            <a href="https://scholarships360.org/scholarships/search/10000-no-essay-scholarship/">
              $10,000 "No Essay" Scholarship Apply
            </a>
            <a href="https://app.scholarships360.org/?scholarship=BvLoOP8ZLZUIBQfkSxVi">Get Started</a>
            <a href="https://app.scholarships360.org/dashboard/scholarships/minecraft-scholarship">Start Applying</a>
          </body>
        </html>
        """,
        source_name="scholarships360",
    )

    assert result == "https://app.scholarships360.org/dashboard/scholarships/minecraft-scholarship"


def test_extract_application_link_finds_external_sponsor_link_from_scholarships360_detail_page():
    from application_targets import extract_application_link

    result = extract_application_link(
        url="https://scholarships360.org/scholarships/search/hawaii-chapter-afcea-stem-scholarships/",
        html="""
        <html>
          <body>
            <p class="re-scholarship-main-learn-on-website">
              Learn more and apply through the scholarship program’s website
              <a href="https://www.afceahawaii.org/education-programs" target="_blank">here</a>
            </p>
          </body>
        </html>
        """,
        source_name="scholarships360",
    )

    assert result == "https://www.afceahawaii.org/education-programs"


def test_extract_application_link_ignores_generic_bold_apply_root():
    from application_targets import extract_application_link

    result = extract_application_link(
        url="https://bold.org/scholarships/justin-moeller-memorial-scholarship/",
        html="""
        <html>
          <body>
            <a href="/apply/">Apply Now</a>
          </body>
        </html>
        """,
        source_name="bold_org",
    )

    assert result is None


def test_classify_bold_category_page_as_listing():
    from application_targets import classify_page

    result = classify_page(
        url="https://bold.org/scholarships/by-major/computer-science-scholarships/",
        html="""
        <html>
          <body>
            <h1>Top Computer Science Scholarships to Apply for in March 2026</h1>
            <a href="/apply/">Apply for 90 scholarships</a>
            <a href="/scholarships/justin-moeller-memorial-scholarship/">Justin Moeller Memorial Scholarship</a>
            <a href="/scholarships/ben-brock-memorial-scholarship/">Ben Brock Memorial Scholarship</a>
          </body>
        </html>
        """,
        source_name="bold_org",
    )

    assert result["page_kind"] == "listing"
    assert result["is_application_target"] is False


def test_classify_bold_scholarship_detail_page_as_detail_despite_generic_auth_ctas():
    from application_targets import classify_page

    result = classify_page(
        url="https://bold.org/scholarships/justin-moeller-memorial-scholarship/",
        html="""
        <html>
          <head>
            <title>Justin Moeller Memorial Scholarship | Bold.org</title>
          </head>
          <body>
            <a href="https://app.bold.org/login">Login</a>
            <a href="/apply/">Join Bold.org</a>
            <h1>Justin Moeller Memorial Scholarship</h1>
            <p>This scholarship aims to support underrepresented students.</p>
            <a href="/scholarships/ben-brock-memorial-scholarship/">Related scholarship</a>
          </body>
        </html>
        """,
        source_name="bold_org",
    )

    assert result["page_kind"] == "detail"
    assert result["is_application_target"] is False


def test_classify_bold_detail_page_stays_detail_even_with_generic_apply_for_scholarships_copy():
    from application_targets import classify_page

    result = classify_page(
        url="https://bold.org/scholarships/justin-moeller-memorial-scholarship/",
        html="""
        <html>
          <head>
            <title>Justin Moeller Memorial Scholarship | Bold.org</title>
          </head>
          <body>
            <h1>Justin Moeller Memorial Scholarship</h1>
            <p>This scholarship aims to support underrepresented students.</p>
            <footer>
              <a href="/scholarships/by-major/computer-science-scholarships/">Apply for 500 scholarships</a>
            </footer>
          </body>
        </html>
        """,
        source_name="bold_org",
    )

    assert result["page_kind"] == "detail"


def test_classify_scholarships360_dashboard_route_as_login_required_even_without_password_markup():
    from application_targets import classify_page

    result = classify_page(
        url="https://app.scholarships360.org/dashboard/scholarships/women-in-stem-empowerment-scholarship",
        html="""
        <html>
          <head><title>Scholarships360</title></head>
          <body>
            <div id="__next"></div>
            <script src="/_next/static/chunks/app.js"></script>
          </body>
        </html>
        """,
        source_name="scholarships360",
    )

    assert result["page_kind"] == "login"
    assert result["is_application_target"] is False


def test_classify_scholarships360_review_page_as_application_target():
    from application_targets import classify_page

    result = classify_page(
        url="https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship/review",
        html="""
        <html>
          <body>
            <h1>Review your application</h1>
            <section>
              <h2>Dan Herbatschek Scholarship</h2>
              <p>Essay response</p>
              <button type="button">Back</button>
              <button type="submit">Submit application</button>
            </section>
          </body>
        </html>
        """,
        source_name="scholarships360",
    )

    assert result["page_kind"] == "review"
    assert result["is_application_target"] is True


def test_classify_scholarships360_submitted_page_as_confirmation():
    from application_targets import classify_page

    result = classify_page(
        url="https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship/submitted",
        html="""
        <html>
          <body>
            <h1>Application submitted</h1>
            <p>Thanks for applying to the Dan Herbatschek Scholarship.</p>
          </body>
        </html>
        """,
        source_name="scholarships360",
    )

    assert result["page_kind"] == "confirmation"
    assert result["is_application_target"] is False


def test_classify_bold_authenticated_apply_page_as_application_target():
    from application_targets import classify_page

    result = classify_page(
        url="https://app.bold.org/scholarships/justin-moeller-memorial-scholarship/apply",
        html="""
        <html>
          <body>
            <h1>Justin Moeller Memorial Scholarship</h1>
            <form action="/scholarships/justin-moeller-memorial-scholarship/review">
              <label>Tell us about yourself</label>
              <textarea name="essay"></textarea>
              <button type="submit">Continue to review</button>
            </form>
          </body>
        </html>
        """,
        source_name="bold_org",
    )

    assert result["page_kind"] == "application"
    assert result["is_application_target"] is True


def test_classify_bold_submitted_page_as_confirmation():
    from application_targets import classify_page

    result = classify_page(
        url="https://app.bold.org/scholarships/justin-moeller-memorial-scholarship/submitted",
        html="""
        <html>
          <body>
            <h1>You're all set</h1>
            <p>Your application has been submitted.</p>
          </body>
        </html>
        """,
        source_name="bold_org",
    )

    assert result["page_kind"] == "confirmation"
    assert result["is_application_target"] is False


def test_extract_fastweb_provider_application_link():
    from application_targets import extract_application_link

    result = extract_application_link(
        url="https://www.fastweb.com/college-scholarships/scholarships/179893-american-public-power-association-deed-scholarship",
        html="""
        <html>
          <body>
            <h1>American Public Power Association DEED Scholarship</h1>
            <h2>Ready to apply?</h2>
            <p>Visit the provider's website to get more information and apply:</p>
            <a href="https://www.publicpower.org/deed-scholarship">Provider website</a>
          </body>
        </html>
        """,
        source_name="fastweb",
    )

    assert result == "https://www.publicpower.org/deed-scholarship"


def test_classify_application_form_as_application_target():
    from application_targets import classify_page

    result = classify_page(
        url="https://apply.example.org/scholarships/submit",
        html="""
        <html>
          <body>
            <h1>Apply Now</h1>
            <form action="/submit">
              <label>Full name</label>
              <input name="full_name" />
              <label>Email</label>
              <input name="email" />
              <button type="submit">Submit application</button>
            </form>
          </body>
        </html>
        """,
        source_name="example_source",
    )

    assert result["page_kind"] == "application"
    assert result["is_application_target"] is True
