<?php
/**
 * Search widget and template form for TheSource child theme.
 *
 * @package PAUSATF_TheSource_Child
 */

?>
<form role="search" method="get" class="search-form" action="<?php echo esc_url( home_url( '/' ) ); ?>"
	<?php if ( ! empty( $args['aria_label'] ) ) : ?>
		aria-label="<?php echo esc_attr( $args['aria_label'] ); ?>"
	<?php endif; ?>
>
	<label>
		<span class="screen-reader-text"><?php esc_html_e( 'Search this site', 'TheSource' ); ?></span>
		<input type="search" name="s" value="<?php echo esc_attr( get_search_query( false ) ); ?>" />
	</label>
	<input type="submit" value="<?php esc_attr_e( 'Search', 'TheSource' ); ?>" />
</form>
