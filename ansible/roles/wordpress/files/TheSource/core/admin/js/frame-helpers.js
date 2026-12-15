/*                    ,-,-
                     / / |
   ,-'             _/ / /
  (-_          _,-' `Z_/
   "#:      ,-'_,-.    \  _
    #'    _(_-'_()\     \" |
  ,--_,--'                 |
 / ""                      L-'\
 \,--^---v--v-._        /   \ |
   \_________________,-'      |
                    \
                     \
                      \
 NOTE: The code in this file will be executed multiple times! */

function resolveFrame() {
  let top;
  try {
    // Reading document verifies same-origin access before using the outer frame.
    top = window.top.document ? window.top : null;
  } catch {
    return window;
  }

  if (top && top.__Cypress__) {
    return window.parent === top ? window : window.parent;
  }

  return top || window;
}

export const top_window = resolveFrame();
export const is_iframe = top_window !== window.self;
