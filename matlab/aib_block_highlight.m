function json = aib_block_highlight(modelName, blockPath, on)
%AIB_BLOCK_HIGHLIGHT  Flash/persistently highlight a block in the Simulink editor.
%   This is what makes an attached session pleasant to watch: the user sees the
%   exact block the AI is talking about. With on = false the highlight is removed.
if nargin < 3 || isempty(on)
    on = true;
end
full = aib_resolve_block(modelName, blockPath);
if on
    hilite_system(full);
else
    hilite_system(full, 'none');
end
info = struct('block', full, 'highlighted', logical(on));
json = jsonencode(info);
end
