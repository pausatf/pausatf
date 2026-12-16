<form method="get" id="searchform" action="<?php echo esc_url( home_url( '/' ) ); ?>/">
    <div>
        <label>
            <span class="et-form-label"><?php esc_html_e( 'Search this site', 'TheSource' ); ?></span>
            <input type="text" value="<?php echo esc_attr( get_search_query() ); ?>" name="s" id="s" />
        </label>
        <input type="submit" id="searchsubmit" value="<?php esc_attr_e('Search','TheSource'); ?>" />
    </div>
</form>
