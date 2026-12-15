(function($){
	var ET_Google_Fonts = function(element, options){
		this.element = element;
		this.custom_select_link = null;
		this.custom_dropdown = null;
		this.frontend_customizer = $('body').hasClass( 'et_frontend_customizer' ) ? true : false;

		this.options = jQuery.extend({}, this.defaults, options);

		this.create_dropdown();
	}

	ET_Google_Fonts.prototype = {
		defaults: {
			apply_font_to	: 'body',
			used_for		: 'et_body_font'
		},

		create_dropdown: function() {
			var self = this;

			// The original select owns the value and keyboard interaction.
			this.element.addClass( 'et_google_font_main_select' );
			this.custom_select_link = $( '<span class="et_google_font_custom_select" aria-hidden="true"><span class="et_filter_text"></span></span>' ).insertAfter( this.element );
			this.custom_dropdown = $( '<ul class="et_google_font_options" aria-hidden="true"></ul>' ).insertAfter( this.custom_select_link );

			this.element.find( 'option' ).each( function() {
				$( '<li>' ).text( this.text ).addClass( self.fontname_to_class( this.text ) )
					.appendTo( self.custom_dropdown );
			} );

			this.sync_selection();
			this.element.on( 'change', $.proxy( this.change_font, this ) );
			this.element.on( 'focus', $.proxy( this.close_dropdown, this ) );
			this.custom_select_link.on( 'click', function( event ) {
				event.preventDefault();
				self.custom_dropdown.show().addClass( 'et_google_font_open' );
				self.custom_select_link.hide();
			} );
			this.custom_dropdown.on( 'click', 'li', function( event ) {
				event.preventDefault();
				var index = $( this ).index();
				self.close_dropdown();
				if ( index !== self.element.prop( 'selectedIndex' ) ) {
					self.element.prop( 'selectedIndex', index ).trigger( 'change' );
				}
			} );
		},

		sync_selection: function() {
			var index = this.element.prop( 'selectedIndex' ),
				$items = this.custom_dropdown.children().removeClass( 'et_google_font_active' ),
				$selected = index < 0 ? $items.first() : $items.eq( index );

			this.custom_select_link.find( '.et_filter_text' )
				.attr( 'class', 'et_filter_text ' + this.fontname_to_class( $selected.text() ) )
				.text( $selected.text() );
			$selected.addClass( 'et_google_font_active' );
		},

		close_dropdown: function() {
			this.custom_select_link.css( 'display', '' );
			this.custom_dropdown.hide().removeClass( 'et_google_font_open' );
		},

		maybe_request_font: function( font_name, font_option ) {
			if ('none' === font_option.val()) {
				return;
			}

			if ('on' === font_option.data('standard')) {
				return;
			}

			var $head      = this.frontend_customizer ? $('head') : $('#customize-preview iframe').contents().find('head');
			var font_class = this.fontname_to_class(font_name);

			// process custom user fonts
			if ('undefined' !== typeof et_google_fonts_data.user_fonts && 'undefined' !== typeof et_google_fonts_data.user_fonts[font_name]) {
				if ($head.find('style#' + font_class).length > 0) {
					return;
				}

				var savedFontFiles = 'undefined' !== typeof et_google_fonts_data.user_fonts[font_name]['font_url'] ? et_google_fonts_data.user_fonts[font_name]['font_url'] : '';
				var fontSrc        = 'string' === typeof savedFontFiles ? "src: url('" + savedFontFiles + "');" : '';

				// generate the @font-face src from the uploaded font files
				// all the font formats have to be added in certain order to provide the best browser support
				if ('' === fontSrc && 'string' !== typeof savedFontFiles) {
				  var allFontFiles = {
					'eot': {
					  'url'    : 'undefined' !== typeof savedFontFiles['eot'] ? savedFontFiles['eot'] : false,
					  'format' : 'embedded-opentype',
					},
					'woff2': {
					  'url'    : 'undefined' !== typeof savedFontFiles['woff2'] ? savedFontFiles['woff2'] : false,
					  'format' : 'woff2',
					},
					'woff': {
					  'url'    : 'undefined' !== typeof savedFontFiles['woff'] ? savedFontFiles['woff'] : false,
					  'format' : 'woff',
					},
					'ttf': {
					  'url'    : 'undefined' !== typeof savedFontFiles['ttf'] ? savedFontFiles['ttf'] : false,
					  'format' : 'truetype',
					},
					'otf': {
					  'url'    : 'undefined' !== typeof savedFontFiles['otf'] ? savedFontFiles['otf'] : false,
					  'format' : 'opentype',
					},
				  };

				  if (allFontFiles['eot']['url']) {
					fontSrc = "src: url('" + allFontFiles['eot']['url'] + "'); src: url('" + allFontFiles['eot']['url'] + "?#iefix') format('embedded-opentype')";
				  }

				  jQuery.each(allFontFiles, function(extension, fontData) {
					if ('eot' !== extension && fontData.url) {
					  fontSrc += '' === fontSrc ? 'src: ' : ', ';
					  fontSrc += "url('" + fontData.url + "') format('" + fontData.format + "')";
					}
				  });
				}

				$head.append('<style id="' + font_class + '">@font-face{font-family:"' + font_name + '"; ' +  fontSrc + ';}</style>');

				return;
			}

			var font_styles = 'undefined' !== typeof font_option.data('parent_styles') && '' !== font_option.data('parent_styles') ? ':' + font_option.data('parent_styles') : '';
			var subset      = 'undefined' !== typeof font_option.data('parent_subset') && '' !== font_option.data('parent_subset') ? '&' + subset : '';

			if ($head.find('link#' + font_class).length > 0) {
				return;
			}

			$head.append('<link id="' + font_class + '" href="//fonts.googleapis.com/css?family=' + this.convert_to_google_font_name(font_name) + font_styles + subset + '" rel="stylesheet" type="text/css" />');
		},

		apply_font: function( font_name, font_option ) {
			var $head = this.frontend_customizer ? $('head') : $( "#customize-preview iframe" ).contents().find('head'),
				font_weight = '';

			$head.find( 'style.' + this.options.used_for ).remove();

			if ( font_option.val() === 'none' )
				return;

			font_weight = typeof font_option.data( 'parent_font' ) !== 'undefined' && '' !== font_option.data( 'parent_font' ) ? 'font-weight:' + font_option.data( 'current_styles' ) : '';

				$head.append( '<style class="' + this.options.used_for + '">' + this.options.apply_font_to + ' { font-family: "' + font_name + '", sans-serif; ' + font_weight + ' } </style>' );
		},

		change_font: function() {
			var $active_option = this.element.find( 'option:selected' ),
				font_name = $active_option.data( 'parent_font' ) || $active_option.val();

			this.sync_selection();
			this.maybe_request_font( font_name, $active_option );
			this.apply_font( font_name, $active_option );
		},

		convert_to_google_font_name: function( font_name ) {
			return font_name.replace(/ /g,'+');
		},

		fontname_to_class: function( option_value ) {
			return 'et_gf_' + option_value.replace(/ /g,'_').toLowerCase();
		}
	}

	$.fn.et_google_fonts = function(options){
		return this.each( function() {
			var $select = $( this );
			if ( ! $select.data( 'etGoogleFonts' ) ) {
				$select.data( 'etGoogleFonts', new ET_Google_Fonts( $select, options ) );
			}
		} );
	};

	$(document).ready( function() {
		var et_heading_font_option_name = '[heading_font]',
			et_body_font_option_name = '[body_font]',
			et_buttons_font_option_name = '[all_buttons_font]',
			et_secondary_nav_font_option_name = '[secondary_nav_font]',
			et_primary_nav_font_option_name = '[primary_nav_font]',
			et_slide_nav_font_option_name = '[slide_nav_font]';

		if ( typeof et_google_fonts !== 'undefined' && et_google_fonts.options_in_one_row == 0 ) {
			et_heading_font_option_name = '_heading_font';
			et_body_font_option_name = '_body_font';
			et_buttons_font_option_name = '_all_buttons_font';
			et_primary_nav_font_option_name = '_primary_nav_font';
			et_secondary_nav_font_option_name = '_secondary_nav_font';
			et_slide_nav_font_option_name = '_slide_nav_font';
		}

		$('select[data-customize-setting-link$="' + et_heading_font_option_name + '"]').et_google_fonts({apply_font_to	: 'h1, h2, h3, h4, h5, h6, h1 a, h2 a, h3 a, h4 a, h5 a, h6 a', used_for : 'et_heading_font'});
		$('select[data-customize-setting-link$="' + et_body_font_option_name + '"]').et_google_fonts({apply_font_to	: 'body', used_for : 'et_body_font'});
		$('select[data-customize-setting-link$="' + et_buttons_font_option_name + '"]').et_google_fonts({apply_font_to	: '.et_pb_button', used_for : 'et_all_buttons_font'});
		$('select[data-customize-setting-link$="' + et_primary_nav_font_option_name + '"]').et_google_fonts({apply_font_to	: '#main-header, #et-top-navigation', used_for : 'et_primary_nav_font'});
		$('select[data-customize-setting-link$="' + et_secondary_nav_font_option_name + '"]').et_google_fonts({apply_font_to	: '#top-header .container', used_for : 'et_secondary_nav_font'});
		$('select[data-customize-setting-link$="' + et_slide_nav_font_option_name + '"]').et_google_fonts({apply_font_to	: '.et_slide_in_menu_container, .et_slide_in_menu_container .et-search-field', used_for : 'et_slide_nav_font'});
	} );
})(jQuery)
