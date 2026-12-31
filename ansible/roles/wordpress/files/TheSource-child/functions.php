<?php
/**
 * TheSource Child Theme Functions
 *
 * @package TheSource-child
 */

// Exit if accessed directly.
if ( ! defined( 'ABSPATH' ) ) {
	exit;
}


/**
 * Print the child stylesheet first in the document head, with a version.
 *
 * The header template used to print this link by hand, ahead of wp_head() and
 * without a version, so browsers kept a stale copy for the whole cache
 * lifetime. It stays a plain link at priority 0 on purpose: that keeps it
 * ahead of the parent theme's color scheme and every enqueued style, which is
 * the cascade the site was built against, and keeps it render-blocking. Sent
 * through the style queue, Jetpack Boost defers it and the page paints unstyled.
 */
function thesource_child_print_stylesheet() {
	$href = add_query_arg( 'ver', (string) filemtime( get_stylesheet_directory() . '/style.css' ), get_stylesheet_uri() );

	// phpcs:ignore WordPress.WP.EnqueuedResources.NonEnqueuedStylesheet -- See the function comment.
	echo '<link rel="stylesheet" id="thesource-child-style-css" href="' . esc_url( $href ) . '" media="screen" />' . "
";
}
add_action( 'wp_head', 'thesource_child_print_stylesheet', 0 );

/**
 * Enqueue scripts and styles for the theme
 */
function thesource_child_enqueue_scripts() {
	// Use static version for proper browser caching
	// Increment version when making changes to CSS/JS files.
	$version = '1.3.3';

	// Enqueue parent theme's style.css.
	wp_enqueue_style( 'parent-style', get_template_directory_uri() . '/style.css', array(), wp_styles()->default_version );

	// Enqueue child theme's dropdown.css.
	wp_enqueue_style( 'child-dropdown', get_stylesheet_directory_uri() . '/dropdown.css', array( 'parent-style' ), $version );

	// Enqueue red theme overrides.
	wp_enqueue_style( 'red-style', get_stylesheet_directory_uri() . '/style-Red.css', array( 'child-dropdown' ), $version );

	// Enqueue responsive mobile overrides.
	wp_enqueue_style( 'thesource-child-mobile', get_stylesheet_directory_uri() . '/mobile.css', array( 'red-style' ), (string) filemtime( get_stylesheet_directory() . '/mobile.css' ) );
	wp_enqueue_script( 'thesource-child-mobile-nav', get_stylesheet_directory_uri() . '/mobile-nav.js', array(), $version, true );

	// Add browser-specific CSS.
	$user_agent = filter_input( INPUT_SERVER, 'HTTP_USER_AGENT' );

	if ( $user_agent && str_contains( $user_agent, 'Chrome' ) ) {
		wp_enqueue_style( 'chrome-fixes', get_stylesheet_directory_uri() . '/chrome-fixes.css', array( 'child-dropdown' ), $version );
	}

	// Enqueue comment-reply only on posts/pages with open comments.
	if ( is_singular() && comments_open() ) {
		wp_enqueue_script( 'comment-reply' );
	}

	// Enqueue jQuery first.
	wp_enqueue_script( 'jquery' );

	// Enqueue superfish.js.
	wp_enqueue_script( 'superfish', get_template_directory_uri() . '/js/superfish.js', array( 'jquery' ), $version, true );

	// Initialize superfish.
	wp_add_inline_script(
		'superfish',
		'jQuery(document).ready(function($) {
            setTimeout(function() {
                try {
                    $("ul.superfish, ul.nav").superfish({
                        delay: 200,
                        animation: {opacity:"show",height:"show"},
                        speed: "fast",
                        autoArrows: true,
                        dropShadows: false,
                        disableHI: false,
                        onBeforeShow: function() {
                            $(this).css("display", "none").show();
                        }
                    });
                    // Menu items with a dropdown get room for the arrow.
                    $("ul.nav > li > a.sf-with-ul").parent("li").addClass("sf-ul");
                } catch(e) {
                    console.error("Error initializing superfish: " + e.message);
                }
            }, 500);
        });'
	);
}
add_action( 'wp_enqueue_scripts', 'thesource_child_enqueue_scripts', 999 );

/**
 * Add browser class to body
 *
 * @param array $classes The body classes.
 * @return array Modified body classes
 */
function thesource_child_browser_body_class( $classes ) {
	$user_agent = filter_input( INPUT_SERVER, 'HTTP_USER_AGENT' );

	if ( ! $user_agent ) {
		return $classes;
	}

	if ( str_contains( $user_agent, 'Chrome' ) ) {
		$classes[] = 'browser-chrome';
	} elseif ( str_contains( $user_agent, 'Safari' ) ) {
		$classes[] = 'browser-safari';
	} elseif ( str_contains( $user_agent, 'Firefox' ) ) {
		$classes[] = 'browser-firefox';
	}

	return $classes;
}
add_filter( 'body_class', 'thesource_child_browser_body_class' );

/**
 * Register social media link controls in the Customizer.
 * Allows Cynci to update URLs via Appearance → Customize → Social Media Links.
 *
 * @param WP_Customize_Manager $wp_customize Customizer instance.
 */
function pausatf_social_customize_register( WP_Customize_Manager $wp_customize ) {
	$wp_customize->add_section(
		'pausatf_social',
		array(
			'title'    => __( 'Social Media Links', 'TheSource' ),
			'priority' => 30,
		)
	);

	$controls = array(
		'pausatf_social_facebook'  => array(
			'label'   => __( 'Facebook URL', 'TheSource' ),
			'default' => 'https://www.facebook.com/pausatf',
		),
		'pausatf_social_instagram' => array(
			'label'   => __( 'Instagram URL', 'TheSource' ),
			'default' => 'https://www.instagram.com/usatfpacificassoc/',
		),
		'pausatf_social_youtube'   => array(
			'label'   => __( 'YouTube URL (leave blank to hide)', 'TheSource' ),
			'default' => 'https://www.youtube.com/channel/UC4UDU5_ALy26O1vU6rAOjjA',
		),
	);

	foreach ( $controls as $id => $args ) {
		$wp_customize->add_setting(
			$id,
			array(
				'default'           => $args['default'],
				'sanitize_callback' => 'esc_url_raw',
				'transport'         => 'refresh',
			)
		);
		$wp_customize->add_control(
			$id,
			array(
				'label'   => $args['label'],
				'section' => 'pausatf_social',
				'type'    => 'url',
			)
		);
	}
}
add_action( 'customize_register', 'pausatf_social_customize_register' );

/**
 * Use classic widgets editor for legacy theme compatibility.
 *
 * The block-based widgets screen can fail for this legacy theme stack.
 * For stable operations, force the classic widgets UI in wp-admin.
 */
add_filter( 'use_widgets_block_editor', '__return_false' );

/**
 * Replace social media menu item titles with SVG icons.
 *
 * White icons for the top navigation (red background), brand colors in the
 * footer. Each icon carries the menu item's title as its accessible name, so
 * the link is not announced as an unnamed link.
 *
 * @param string   $title Menu item title.
 * @param WP_Post  $item  Menu item.
 * @param stdClass $args  wp_nav_menu() arguments.
 * @return string Title, or the icon markup for a social link.
 */
function pausatf_social_nav_icons( $title, $item, $args ) {
	if ( ! isset( $item->url ) ) {
		return $title;
	}

	$is_footer = isset( $args->theme_location ) && 'footer-menu' === $args->theme_location;
	$fb_color  = $is_footer ? '#1877F2' : '#fff';
	$yt_color  = $is_footer ? '#FF0000' : '#fff';

	$icons = array(
		'facebook.com'  => '<svg width="20" height="20" viewBox="0 0 24 24" fill="' . $fb_color . '"><path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z"/></svg>',
		'instagram.com' => $is_footer
			? '<svg width="20" height="20" viewBox="0 0 24 24"><defs><radialGradient id="ig" cx="30%" cy="107%" r="150%"><stop offset="0%" stop-color="#fdf497"/><stop offset="5%" stop-color="#fdf497"/><stop offset="45%" stop-color="#fd5949"/><stop offset="60%" stop-color="#d6249f"/><stop offset="90%" stop-color="#285AEB"/></radialGradient></defs><path fill="url(#ig)" d="M12 2.163c3.204 0 3.584.012 4.85.07 3.252.148 4.771 1.691 4.919 4.919.058 1.265.069 1.645.069 4.849 0 3.205-.012 3.584-.069 4.849-.149 3.225-1.664 4.771-4.919 4.919-1.266.058-1.644.07-4.85.07-3.204 0-3.584-.012-4.849-.07-3.26-.149-4.771-1.699-4.919-4.92-.058-1.265-.07-1.644-.07-4.849 0-3.204.013-3.583.07-4.849.149-3.227 1.664-4.771 4.919-4.919 1.266-.057 1.645-.069 4.849-.069zM12 0C8.741 0 8.333.014 7.053.072 2.695.272.273 2.69.073 7.052.014 8.333 0 8.741 0 12c0 3.259.014 3.668.072 4.948.2 4.358 2.618 6.78 6.98 6.98C8.333 23.986 8.741 24 12 24c3.259 0 3.668-.014 4.948-.072 4.354-.2 6.782-2.618 6.979-6.98.059-1.28.073-1.689.073-4.948 0-3.259-.014-3.667-.072-4.947-.196-4.354-2.617-6.78-6.979-6.98C15.668.014 15.259 0 12 0zm0 5.838a6.162 6.162 0 100 12.324 6.162 6.162 0 000-12.324zM12 16a4 4 0 110-8 4 4 0 010 8zm6.406-11.845a1.44 1.44 0 100 2.881 1.44 1.44 0 000-2.881z"/></svg>'
			: '<svg width="20" height="20" viewBox="0 0 24 24" fill="#fff"><path d="M12 2.163c3.204 0 3.584.012 4.85.07 3.252.148 4.771 1.691 4.919 4.919.058 1.265.069 1.645.069 4.849 0 3.205-.012 3.584-.069 4.849-.149 3.225-1.664 4.771-4.919 4.919-1.266.058-1.644.07-4.85.07-3.204 0-3.584-.012-4.849-.07-3.26-.149-4.771-1.699-4.919-4.92-.058-1.265-.07-1.644-.07-4.849 0-3.204.013-3.583.07-4.849.149-3.227 1.664-4.771 4.919-4.919 1.266-.057 1.645-.069 4.849-.069zM12 0C8.741 0 8.333.014 7.053.072 2.695.272.273 2.69.073 7.052.014 8.333 0 8.741 0 12c0 3.259.014 3.668.072 4.948.2 4.358 2.618 6.78 6.98 6.98C8.333 23.986 8.741 24 12 24c3.259 0 3.668-.014 4.948-.072 4.354-.2 6.782-2.618 6.979-6.98.059-1.28.073-1.689.073-4.948 0-3.259-.014-3.667-.072-4.947-.196-4.354-2.617-6.78-6.979-6.98C15.668.014 15.259 0 12 0zm0 5.838a6.162 6.162 0 100 12.324 6.162 6.162 0 000-12.324zM12 16a4 4 0 110-8 4 4 0 010 8zm6.406-11.845a1.44 1.44 0 100 2.881 1.44 1.44 0 000-2.881z"/></svg>',
		'youtube.com'   => '<svg width="20" height="20" viewBox="0 0 24 24" fill="' . $yt_color . '"><path d="M23.498 6.186a3.016 3.016 0 00-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 00.502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 002.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 002.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/></svg>',
	);

	foreach ( $icons as $domain => $svg ) {
		if ( str_contains( $item->url, $domain ) ) {
			$label = trim( wp_strip_all_tags( $title ) );
			return str_replace( '<svg ', '<svg role="img" aria-label="' . esc_attr( $label ) . '" ', $svg );
		}
	}

	return $title;
}
add_filter( 'nav_menu_item_title', 'pausatf_social_nav_icons', 10, 3 );

/**
 * Stop loading the emoji detection script and its styles.
 *
 * The script starts a blob worker that the site's Content-Security-Policy
 * blocks, which logged an error on every page. Browsers draw emoji natively.
 */
function pausatf_disable_emoji_detection() {
	remove_action( 'wp_head', 'print_emoji_detection_script', 7 );
	remove_action( 'wp_enqueue_scripts', 'wp_enqueue_emoji_styles' );
	remove_action( 'wp_print_styles', 'print_emoji_styles' );
}
add_action( 'init', 'pausatf_disable_emoji_detection' );

/**
 * Give embedded frames in page content a title when the editor left it out.
 *
 * Screen readers announce an untitled frame as "frame" with no hint of what
 * it holds. Only the missing attribute is added; the rest of the markup is
 * left byte for byte as written.
 *
 * @param string $content Post content.
 * @return string Post content with titled frames.
 */
function pausatf_title_embedded_frames( $content ) {
	if ( ! is_string( $content ) || false === stripos( $content, '<iframe' ) ) {
		return $content;
	}

	$tags = new WP_HTML_Tag_Processor( $content );

	while ( $tags->next_tag( 'IFRAME' ) ) {
		$title = $tags->get_attribute( 'title' );

		if ( is_string( $title ) && '' !== trim( $title ) ) {
			continue;
		}

		$host = (string) wp_parse_url( (string) $tags->get_attribute( 'src' ), PHP_URL_HOST );

		if ( str_contains( $host, 'calendar.google.' ) ) {
			$label = __( 'Event calendar', 'TheSource' );
		} elseif ( str_contains( $host, 'youtube' ) || str_contains( $host, 'youtu.be' ) || str_contains( $host, 'vimeo.com' ) ) {
			$label = __( 'Video', 'TheSource' );
		} else {
			$label = __( 'Embedded content', 'TheSource' );
		}

		$tags->set_attribute( 'title', $label );
	}

	return $tags->get_updated_html();
}
add_filter( 'the_content', 'pausatf_title_embedded_frames', 20 );
