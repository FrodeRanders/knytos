%% SPDX-License-Identifier: Apache-2.0
%% Host-only resource/BEAM validation. No application callback executes here.
-module(knytos_package).
-export([validate/0]).

validate() ->
    try
        [Dir,Kernel,Stdlib,Output] = init:get_plain_arguments(),
        [Resource] = filelib:wildcard(filename:join(Dir,"*.app")),
        Name = filename:basename(Resource,".app"),
        {ok,[{application,App,Props}]} = file:consult(Resource),
        true = is_atom(App) andalso atom_to_list(App) =:= Name,
        false = lists:member(App,[kernel,stdlib]),
        true = is_list(Props),
        true = lists:all(fun({Key,_}) -> is_atom(Key); (_) -> false end,Props),
        Keys = [Key || {Key,_} <- Props],
        true = length(Keys) =:= length(lists:usort(Keys)),
        Version = proplists:get_value(vsn,Props),
        true = is_list(Version) andalso length(Version) > 0 andalso length(Version) =< 32,
        true = lists:all(fun(C) -> (C >= $a andalso C =< $z) orelse
             (C >= $A andalso C =< $Z) orelse (C >= $0 andalso C =< $9)
             orelse lists:member(C,"._+-") end,Version),
        Dependencies = proplists:get_value(applications,Props),
        [kernel,stdlib] = lists:sort(Dependencies),
        [] = proplists:get_value(included_applications,Props,[]),
        [] = proplists:get_value(start_phases,Props,[]),
        Env = proplists:get_value(env,Props,[]),
        true = is_list(Env),
        true = lists:all(fun({Key,_}) -> is_atom(Key); (_) -> false end,Env),
        true = length(Env) =:= length(lists:usort([K || {K,_} <- Env])),
        Registered = proplists:get_value(registered,Props,[]),
        true = is_list(Registered) andalso lists:all(fun is_atom/1,Registered),
        true = length(Registered) =:= length(lists:usort(Registered)),
        SharedNames = resource_names(Kernel,registered) ++ resource_names(Stdlib,registered),
        [] = [N || N <- Registered,lists:member(N,SharedNames)],
        Modules = proplists:get_value(modules,Props),
        true = is_list(Modules) andalso Modules =/= [],
        true = lists:all(fun is_atom/1,Modules),
        true = length(Modules) =:= length(lists:usort(Modules)),
        Reserved = [erlang,erts_internal,init,persistent_term] ++
            resource_modules(Kernel) ++ resource_modules(Stdlib),
        [] = [M || M <- Modules, lists:member(M,Reserved)],
        Names = lists:sort([atom_to_list(M) || M <- Modules]),
        Names = lists:sort([filename:basename(P,".beam") ||
            P <- filelib:wildcard(filename:join(Dir,"*.beam"))]),
        {Callback,Args} = proplists:get_value(mod,Props),
        true = is_atom(Callback) andalso is_list(Args) andalso lists:member(Callback,Modules),
        lists:foreach(fun(M) ->
            {ok,{M,[{exports,Exports}]}} = beam_lib:chunks(
                filename:join(Dir,atom_to_list(M) ++ ".beam"),[exports]),
            case M of
                Callback -> true = lists:member({start,2},Exports),
                            true = lists:member({stop,1},Exports);
                _ -> ok
            end
        end,Modules),
        Data = #{application => list_to_binary(Name), version => list_to_binary(Version),
                 callback => atom_to_binary(Callback),
                 modules => [list_to_binary(N) || N <- Names]},
        ok = file:write_file(Output,json:encode(Data)),
        halt(0)
    catch Class:Reason ->
        io:format(standard_error,"Invalid native application resource/BEAM set: ~p:~p~n",[Class,Reason]),
        halt(2)
    end.

resource_modules(Path) -> resource_names(Path,modules).

resource_names(Path,Key) ->
    {ok,[{application,_,Props}]} = file:consult(Path),
    proplists:get_value(Key,Props,[]).
